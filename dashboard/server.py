#!/usr/bin/env python3
"""
Claims Monitor server (standard library only).

What it does
  * Serves the dashboard and /api/summary (totals of ../processing/post_comparison/*.json).
    Only aggregate numbers are sent to browsers; claim numbers and ADA codes never are.
  * Accepts file uploads over HTTPS, queues them in ../processing/pre_bucket/, and runs
    main.main(<path>) on each one in the background (the same job the PySide
    file_runner_gui_chat.py launcher does).

Security
  * Everything upload-related requires TLS. Without a certificate the server still
    runs, but uploads are refused.
  * A passcode is required for every upload/queue/start call (constant-time compare,
    temporary lockout after repeated failures) unless REQUIRE_PASSCODE=0.
  * Only PDFs are accepted: the name must end in .pdf AND the file must begin with the
    %PDF- signature, so nothing else ever reaches the PDF parser in main.py.
  * Uploaded files are never served back: only a fixed whitelist of dashboard files
    is public, and file names/contents are never included in API responses.
  * Upload names are sanitised, size-capped, and written to disk atomically.

Run (from anywhere):   python3 dashboard/server.py

Optional environment variables
  PORT              default 8000
  UPLOAD_PASSCODE   use this passcode instead of the generated one
  REQUIRE_PASSCODE  set to 0 to let anyone on the LAN upload (still encrypted); default 1
  MAX_UPLOAD_MB     per-file size cap, default 200
  SERVER_NAMES      extra host names / IPs for the certificate, comma separated
  CERT_FILE, KEY_FILE   use your own certificate instead of the self-signed one
"""
import hmac
import importlib
import ipaddress
import json
import os
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import traceback
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock, Thread
from urllib.parse import unquote

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parent                      # holds main.py, dashboard/, processing/
DATA_DIR = PROJECT_ROOT / "processing" / "post_comparison"
PRE_BUCKET = PROJECT_ROOT / "processing" / "pre_bucket"
INCOMING = PROJECT_ROOT / "processing" / ".incoming"   # partial uploads live here
PRIVATE_DIR = HERE / "private"                  # certificate, key, passcode (never served)
ERROR_LOG = HERE / "server_errors.log"

PORT = int(os.environ.get("PORT", "8000"))
MAX_UPLOAD_BYTES = int(float(os.environ.get("MAX_UPLOAD_MB", "200")) * 1024 * 1024)
REQUIRE_PASSCODE = os.environ.get("REQUIRE_PASSCODE", "1").strip().lower() not in {"0", "false", "no", "off"}
PASSCODE = ""                                   # set at startup

# Only these files are ever served from the dashboard folder.
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
}


def log_error(text):
    try:
        with open(ERROR_LOG, "a", encoding="utf-8") as fh:
            fh.write(f"[{datetime.now().isoformat(timespec='seconds')}]\n{text}\n\n")
    except OSError:
        pass


# ======================================================================
# Summary of processed claims (unchanged behaviour)
# ======================================================================
_cache = {}          # path -> ((mtime_ns, size), parsed contribution or None)
_cache_lock = Lock()


def _num(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def parse_file(path):
    """Return this file's contribution, or None if it can't be used."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            doc = json.load(fh)
        if not isinstance(doc, dict):
            return None

        missing = 0.0
        for item in doc.get("discrepancies") or []:
            if not isinstance(item, dict):
                continue
            diff = _num(item.get("discrepancy"))
            if diff is None:
                paid, expected = _num(item.get("amount_paid")), _num(item.get("expected_amount"))
                if paid is None or expected is None:
                    continue
                diff = paid - expected
            if diff < 0:                      # underpaid = money missing
                missing += -diff

        flags = []
        for flag in doc.get("flags") or []:
            if isinstance(flag, dict):
                flag_name = str(flag.get("name") or "unknown")
                # Skip flags marked with FLAG_MOLLIFY (explainer code)
                if "explainer code" in flag_name.upper() or flag_name.lower() == "explainer code":
                    continue
                flags.append((flag_name, str(flag.get("text") or "")))

        return {"missing": missing, "flags": flags}
    except (OSError, ValueError):
        return None


def build_summary():
    if not DATA_DIR.is_dir():
        return None

    files = sorted(p for p in DATA_DIR.iterdir() if p.is_file() and p.suffix.lower() == ".json")
    total_missing = 0.0
    claims = 0
    skipped = 0
    newest = 0.0
    categories = {}      # name -> {"count": n, "description": text}

    with _cache_lock:
        live = set()
        for path in files:
            key = str(path)
            live.add(key)
            try:
                st = path.stat()
            except OSError:
                skipped += 1
                continue
            sig = (st.st_mtime_ns, st.st_size)
            cached = _cache.get(key)
            if cached is None or cached[0] != sig:
                cached = (sig, parse_file(path))
                _cache[key] = cached

            data = cached[1]
            if data is None:
                skipped += 1
                continue

            claims += 1
            newest = max(newest, st.st_mtime)
            total_missing += data["missing"]
            for name, text in data["flags"]:
                entry = categories.setdefault(name, {"count": 0, "description": text})
                entry["count"] += 1

        for stale in set(_cache) - live:      # forget deleted files
            del _cache[stale]

    flagged = [
        {"name": name.replace("_", " ").title(), "description": e["description"], "count": e["count"]}
        for name, e in categories.items()
    ]
    flagged.sort(key=lambda x: x["count"], reverse=True)

    return {
        "totalPaymentsMissing": round(total_missing, 2),
        "totalClaimsProcessed": claims,
        "numberOfFlaggedFields": flagged,
        "skippedFiles": skipped,
        "lastUpdated": datetime.fromtimestamp(newest, timezone.utc).isoformat() if newest else None,
    }


# ======================================================================
# Upload queue + processing (mirrors file_runner_gui_chat.py)
# ======================================================================
state_lock = Lock()
state = {
    "queue": [],        # [{"id", "path": Path, "size"}]
    "running": False,
    "progress": None,   # {"position", "total", "id", "started"}
    "result": None,     # {"completed", "failed": [{"id","error"}], "finishedAt"}
}


def safe_name(raw):
    """Reduce an uploaded file name to a plain, safe base name (or None)."""
    name = unquote(raw or "").replace("\\", "/").split("/")[-1]
    name = "".join(ch for ch in name if ch.isprintable() and ch not in '<>:"|?*').strip(" .")
    return name[:200] if name else None


def unique_destination(name):
    """Never overwrite an existing file (same idea as _available_name in the GUI)."""
    dest = PRE_BUCKET / name
    stem, suffix = Path(name).stem, Path(name).suffix
    index = 1
    while dest.exists():
        dest = PRE_BUCKET / f"{stem}_{index}{suffix}"
        index += 1
    return dest


def process_items(items):
    """Background worker: run main.main() on each queued file, one at a time."""
    completed = 0
    failed = []
    done_ids = set()

    main_module, import_failure = None, None
    try:
        main_module = importlib.import_module("main")
    except BaseException:
        import_failure = traceback.format_exc()
        log_error("Could not import main.py\n" + import_failure)

    try:
        for position, item in enumerate(items, 1):
            with state_lock:
                state["progress"] = {
                    "position": position, "total": len(items),
                    "id": item["id"], "started": time.monotonic(),
                }

            if main_module is None:
                failed.append({"id": item["id"], "error": "ImportError"})
                continue

            try:
                main_module.main(item["path"])
                completed += 1
                done_ids.add(item["id"])
            except (Exception, SystemExit) as exc:
                log_error(f"Error processing {item['path'].name}\n{traceback.format_exc()}")
                failed.append({"id": item["id"], "error": type(exc).__name__})
    finally:
        with state_lock:
            # Finished files leave the queue; failed ones stay so Start retries them.
            state["queue"] = [q for q in state["queue"] if q["id"] not in done_ids]
            state["running"] = False
            state["progress"] = None
            state["result"] = {
                "completed": completed,
                "failed": failed,
                "finishedAt": datetime.now(timezone.utc).isoformat(),
            }


# ---------------------------------------------------------------------
# Passcode protection
# ---------------------------------------------------------------------
FAIL_LIMIT = 5
LOCK_SECONDS = 60
_fails = {}                      # ip -> (count, locked_until)
_fails_lock = Lock()


def lock_remaining(ip):
    with _fails_lock:
        _, until = _fails.get(ip, (0, 0.0))
    return max(0, int(until - time.monotonic()) + 1) if until > time.monotonic() else 0


def record_failure(ip):
    with _fails_lock:
        count, until = _fails.get(ip, (0, 0.0))
        count += 1
        if count >= FAIL_LIMIT:
            count, until = 0, time.monotonic() + LOCK_SECONDS
        _fails[ip] = (count, until)


def clear_failures(ip):
    with _fails_lock:
        _fails.pop(ip, None)


def load_passcode():
    env = os.environ.get("UPLOAD_PASSCODE")
    if env:
        return env
    PRIVATE_DIR.mkdir(exist_ok=True)
    stored = PRIVATE_DIR / "passcode.txt"
    if stored.exists() and stored.read_text().strip():
        return stored.read_text().strip()
    passcode = secrets.token_urlsafe(9)
    stored.write_text(passcode + "\n")
    os.chmod(stored, 0o600)
    return passcode


# ---------------------------------------------------------------------
# TLS (self-signed certificate generated on first run, using openssl)
# ---------------------------------------------------------------------
def local_addresses():
    addrs = {"127.0.0.1"}
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            addrs.add(s.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            addrs.add(info[4][0])
    except OSError:
        pass
    return sorted(addrs)


def ensure_certificate():
    """Return (cert_path, key_path), creating a self-signed pair if needed; None on failure."""
    cert_env, key_env = os.environ.get("CERT_FILE"), os.environ.get("KEY_FILE")
    if cert_env and key_env:
        return cert_env, key_env

    cert, key = PRIVATE_DIR / "server.crt", PRIVATE_DIR / "server.key"
    if cert.exists() and key.exists():
        return str(cert), str(key)

    names = ["DNS:localhost", f"DNS:{socket.gethostname()}"]
    names += [f"IP:{ip}" for ip in local_addresses()]
    for extra in filter(None, (n.strip() for n in os.environ.get("SERVER_NAMES", "").split(","))):
        try:
            ipaddress.ip_address(extra)
            names.append(f"IP:{extra}")
        except ValueError:
            names.append(f"DNS:{extra}")

    PRIVATE_DIR.mkdir(exist_ok=True)
    try:
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
             "-keyout", str(key), "-out", str(cert), "-days", "825",
             "-subj", "/CN=Claims Monitor",
             "-addext", "subjectAltName=" + ",".join(names)],
            check=True, capture_output=True,
        )
        os.chmod(key, 0o600)
        return str(cert), str(key)
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"!! Could not create a TLS certificate ({exc}).")
        return None


# ======================================================================
# HTTP handler
# ======================================================================
class _NotPdf(Exception):
    """Raised when an upload doesn't start with the PDF signature."""


def _discard(rfile, count):
    """Read and throw away the rest of a rejected upload so the client gets a clean reply."""
    try:
        while count > 0:
            chunk = rfile.read(min(1 << 20, count))
            if not chunk:
                break
            count -= len(chunk)
    except OSError:
        pass


class Handler(BaseHTTPRequestHandler):
    server_version = "ClaimsMonitor"
    timeout = 120        # drop stalled connections

    # ---- low-level helpers -------------------------------------------
    def _send(self, status, body, ctype):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status, obj):
        self._send(status, json.dumps(obj).encode(), "application/json")

    def _secure(self):
        return isinstance(self.connection, ssl.SSLSocket)

    def _guard(self):
        """TLS + passcode check for the upload API. True when the caller may proceed."""
        if not self._secure():
            self._json(403, {"error": "HTTPS required"})
            return False
        if not REQUIRE_PASSCODE:
            return True
        ip = self.client_address[0]
        wait = lock_remaining(ip)
        if wait:
            self._json(429, {"error": "Too many attempts", "retryAfter": wait})
            return False
        given = self.headers.get("X-Passcode", "")
        if not hmac.compare_digest(given.encode("utf-8", "ignore"), PASSCODE.encode("utf-8")):
            record_failure(ip)
            self._json(401, {"error": "Incorrect passcode"})
            return False
        clear_failures(ip)
        return True

    # ---- routes --------------------------------------------------------
    def do_GET(self):
        path = self.path.split("?", 1)[0]

        if path == "/api/summary":
            summary = build_summary()
            if summary is None:
                return self._json(503, {"error": "Data folder not found"})
            return self._json(200, summary)

        if path == "/api/config":            # public: tells the page whether to ask for a passcode
            return self._json(200, {"passcodeRequired": REQUIRE_PASSCODE})

        if path == "/api/queue":
            return self._queue()

        if path in STATIC:
            filename, ctype = STATIC[path]
            try:
                return self._send(200, (HERE / filename).read_bytes(), ctype)
            except OSError:
                pass

        self._send(404, b"Not found", "text/plain; charset=utf-8")

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/upload":
            return self._upload()
        if path == "/api/start":
            return self._start()
        self._send(404, b"Not found", "text/plain; charset=utf-8")

    def _queue(self):
        if not self._guard():
            return
        with state_lock:
            progress = None
            if state["progress"]:
                p = state["progress"]
                progress = {
                    "position": p["position"], "total": p["total"], "id": p["id"],
                    "elapsed": int(time.monotonic() - p["started"]),
                }
            body = {
                "maxUploadBytes": MAX_UPLOAD_BYTES,
                "state": "running" if state["running"] else "idle",
                "queue": [{"id": q["id"], "size": q["size"]} for q in state["queue"]],
                "progress": progress,
                "result": state["result"],
            }
        self._json(200, body)

    def _start(self):
        if not self._guard():
            return
        with state_lock:
            if state["running"]:
                return self._json(409, {"error": "Already processing"})
            if not state["queue"]:
                return self._json(409, {"error": "Nothing queued"})
            state["running"] = True
            state["result"] = None
            items = list(state["queue"])
        Thread(target=process_items, args=(items,), daemon=True).start()
        self._json(202, {"started": len(items)})

    def _upload(self):
        if not self._guard():
            return
        self.close_connection = True

        with state_lock:
            if state["running"]:
                return self._json(409, {"error": "Processing in progress"})

        name = safe_name(self.headers.get("X-Filename"))
        if not name:
            return self._json(400, {"error": "Invalid file name"})
        if not name.lower().endswith(".pdf"):
            return self._json(415, {"error": "Only PDF files are accepted"})

        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return self._json(411, {"error": "Length required"})
        if length <= 0:
            return self._json(400, {"error": "Empty file"})
        if length > MAX_UPLOAD_BYTES:
            return self._json(413, {"error": "File too large"})

        INCOMING.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=INCOMING, suffix=".part")
        remaining = length
        try:
            with os.fdopen(fd, "wb") as out:
                first = True
                while remaining > 0:
                    chunk = self.rfile.read(min(1 << 20, remaining))
                    if not chunk:
                        raise ConnectionError("upload interrupted")
                    remaining -= len(chunk)
                    if first:
                        if not chunk.startswith(b"%PDF-"):     # real PDFs always start with this
                            raise _NotPdf()
                        first = False
                    out.write(chunk)

            PRE_BUCKET.mkdir(parents=True, exist_ok=True)
            with state_lock:
                dest = unique_destination(name)
                shutil.move(tmp, str(dest))
                item = {"id": secrets.token_hex(4), "path": dest, "size": length}
                state["queue"].append(item)
        except _NotPdf:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            _discard(self.rfile, remaining)
            return self._json(415, {"error": "Only PDF files are accepted"})
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            log_error("Upload failed\n" + traceback.format_exc())
            try:
                self._json(500, {"error": "Upload failed"})
            except OSError:
                pass
            return

        self._json(201, {"id": item["id"], "size": length})

    def log_message(self, fmt, *args):       # no request logging (keeps file names out of logs)
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if not isinstance(exc, OSError):      # TLS handshake noise, resets, timeouts: ignore
            log_error(traceback.format_exc())


# ======================================================================
if __name__ == "__main__":
    os.chdir(PROJECT_ROOT)                    # so main.py's relative paths behave as with the GUI
    sys.path.insert(0, str(PROJECT_ROOT))     # so "import main" finds the project's main.py

    if INCOMING.is_dir():                     # discard partial uploads from a previous run
        for leftover in INCOMING.glob("*.part"):
            try:
                leftover.unlink()
            except OSError:
                pass

    if REQUIRE_PASSCODE:
        PASSCODE = load_passcode()
    httpd = Server(("0.0.0.0", PORT), Handler)

    tls_files = ensure_certificate()
    if tls_files:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(*tls_files)
        # Handshake happens in each connection's own thread, so one stalled client can't block others.
        httpd.socket = context.wrap_socket(httpd.socket, server_side=True,
                                           do_handshake_on_connect=False)

    scheme = "https" if tls_files else "http"
    print(f"Reading claim files from: {DATA_DIR}")
    print(f"Dashboard:  " + "   ".join(f"{scheme}://{ip}:{PORT}" for ip in local_addresses()))
    if tls_files:
        if REQUIRE_PASSCODE:
            print(f"Upload passcode: {PASSCODE}")
        else:
            print("Passcode DISABLED: anyone on the LAN can upload PDFs (still encrypted).")
        print("(Browsers will warn about the self-signed certificate the first time; "
              "that's expected on a LAN.)")
    else:
        print("UPLOADS DISABLED: no TLS certificate available. Install openssl or set CERT_FILE/KEY_FILE.")

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
