/* ==========================================================
   Claims Monitor — dashboard totals + secure file upload.
   The server (server.py) reads every JSON file in
   ../processing/post_comparison/ and sends back only totals.
   Uploads go to the same server over HTTPS and are processed there.
   ========================================================== */

const CONFIG = {
  summaryUrl: "./api/summary",

  fields: {
    paymentsMissing: "totalPaymentsMissing",
    flaggedFields:   "numberOfFlaggedFields",
    claimsProcessed: "totalClaimsProcessed",
    lastUpdated:     "lastUpdated",
    skippedFiles:    "skippedFiles"
  },

  // Check for new files every N seconds (0 = only when the page opens)
  refreshSeconds: 60,

  currency: "USD",
  locale: undefined
};

/* ---------- Helpers ---------- */
const $ = (id) => document.getElementById(id);

const fmtCurrency = (n) =>
  new Intl.NumberFormat(CONFIG.locale, { style: "currency", currency: CONFIG.currency }).format(n);
const fmtNumber = (n) => new Intl.NumberFormat(CONFIG.locale).format(n);

function fmtBytes(n) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

function setStatus(state, text) {
  $("status").dataset.state = state;
  $("status-text").textContent = text;
}

function showError(message) {
  const banner = $("error-banner");
  banner.textContent = message;
  banner.hidden = !message;
}

/* ---------- Dashboard rendering ---------- */
function renderBreakdown(flagged) {
  const list = $("breakdown-list");
  list.replaceChildren();

  const entries = (Array.isArray(flagged) ? flagged : []).map((f) => ({
    name: f.name ?? "Unknown",
    description: f.description ?? "",
    count: Number(f.count ?? 0)
  }));

  const total = entries.reduce((sum, e) => sum + e.count, 0);
  const max = Math.max(...entries.map((e) => e.count), 1);

  $("kpi-flagged").textContent = fmtNumber(total);
  $("breakdown-total").textContent = entries.length
    ? `${fmtNumber(total)} total across ${entries.length} ${entries.length === 1 ? "type" : "types"}`
    : "";

  if (!entries.length) {
    const li = document.createElement("li");
    li.className = "empty";
    li.textContent = "No flagged fields.";
    list.appendChild(li);
    return;
  }

  entries.sort((a, b) => b.count - a.count);

  for (const { name, description, count } of entries) {
    const li = document.createElement("li");

    const top = document.createElement("div");
    top.className = "row-top";
    const nameEl = document.createElement("span");
    nameEl.className = "row-name";
    nameEl.textContent = name;
    const countEl = document.createElement("span");
    countEl.className = "row-count";
    countEl.textContent = `${fmtNumber(count)} flagged`;
    top.append(nameEl, countEl);

    const bar = document.createElement("div");
    bar.className = "bar";
    const fill = document.createElement("div");
    fill.className = "bar-fill";
    bar.appendChild(fill);

    li.append(top, bar);

    if (description) {
      const desc = document.createElement("p");
      desc.className = "row-desc";
      desc.textContent = description;
      li.appendChild(desc);
    }

    list.appendChild(li);
    requestAnimationFrame(() => { fill.style.width = `${(count / max) * 100}%`; });
  }
}

function render(data) {
  const f = CONFIG.fields;
  const payments = Number(data[f.paymentsMissing]);
  const claims = Number(data[f.claimsProcessed]);

  $("kpi-payments").textContent = Number.isFinite(payments) ? fmtCurrency(payments) : "—";
  $("kpi-claims").textContent = Number.isFinite(claims) ? fmtNumber(claims) : "—";

  renderBreakdown(data[f.flaggedFields]);

  const stamp = data[f.lastUpdated];
  $("last-updated").textContent = stamp ? new Date(stamp).toLocaleString() : "—";

  const skipped = Number(data[f.skippedFiles] || 0);
  const note = $("skipped-note");
  note.hidden = skipped === 0;
  note.textContent = skipped ? `${skipped} unreadable file${skipped === 1 ? "" : "s"} skipped` : "";
}

/* ---------- Dashboard loading ---------- */
let lastSignature = null;

async function loadDashboardData() {
  try {
    const response = await fetch(CONFIG.summaryUrl, { cache: "no-store" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();

    const signature = JSON.stringify(data);
    if (signature !== lastSignature) {
      render(data);
      lastSignature = signature;
    }

    $("last-checked").textContent = new Date().toLocaleTimeString();
    showError("");
    setStatus("online", "System Online");
  } catch (error) {
    console.error("Dashboard loading error:", error);
    setStatus("error", "Data unavailable");
    showError(
      "Couldn't load claim data. Make sure server.py is running and the " +
      "processing/post_comparison folder exists next to the dashboard folder."
    );
  }
}

/* ==========================================================
   Secure upload
   - Only works over HTTPS (the server refuses otherwise).
   - Needs the upload passcode (kept in sessionStorage only).
   - File names stay in this browser tab; the server never sends them back.
   ========================================================== */
const UP = {
  pass: null,
  max: 0,
  queue: [],               // latest queue from the server: [{id, size}]
  names: new Map(),        // id -> original file name (this tab only)
  wasRunning: false,
  uploading: false,
  timer: null,
  idleText: "Drop PDF files here"
};

const store = {
  get() { try { return sessionStorage.getItem("cm-pass"); } catch { return null; } },
  set(v) { try { sessionStorage.setItem("cm-pass", v); } catch { /* ignore */ } },
  clear() { try { sessionStorage.removeItem("cm-pass"); } catch { /* ignore */ } }
};

const mmss = (s) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;

function labelFor(id) {
  if (UP.names.has(id)) return UP.names.get(id);
  const index = UP.queue.findIndex((q) => q.id === id);
  return index >= 0 ? `File ${index + 1}` : "A queued file";
}

function api(path, options = {}) {
  return fetch(path, {
    cache: "no-store",
    ...options,
    headers: { "X-Passcode": UP.pass || "", ...(options.headers || {}) }
  });
}

function showUploadPanel(unlocked) {
  $("unlock-form").hidden = unlocked;
  $("upload-panel").hidden = !unlocked;
  if (!unlocked) {
    UP.pass = null;
    UP.names.clear();
    clearTimeout(UP.timer);
    store.clear();
  }
}

function setDropText(text) { $("dropzone-text").textContent = text; }

function renderQueue(data) {
  UP.queue = data.queue;
  UP.max = data.maxUploadBytes;
  const running = data.state === "running";

  const list = $("queue-list");
  list.replaceChildren();
  data.queue.forEach((item, i) => {
    const li = document.createElement("li");
    const name = document.createElement("span");
    name.className = "queue-name";
    name.textContent = UP.names.get(item.id) || `File ${i + 1}`;
    const size = document.createElement("span");
    size.className = "muted";
    size.textContent = fmtBytes(item.size);
    li.append(name, size);
    list.appendChild(li);
  });
  $("queue-empty").hidden = data.queue.length > 0;

  $("dropzone").classList.toggle("disabled", running);
  $("start-btn").disabled = running || UP.uploading || data.queue.length === 0;

  // Status line (processing progress or last result)
  const label = $("processing-label");
  if (running && data.progress) {
    const p = data.progress;
    label.hidden = false;
    label.classList.remove("error");
    label.textContent = `Processing: ${labelFor(p.id)} (${p.position} of ${p.total}) — ${mmss(p.elapsed)}`;
  } else if (running) {
    label.hidden = false;
    label.classList.remove("error");
    label.textContent = "Starting…";
  } else if (data.result) {
    const { completed, failed } = data.result;
    label.hidden = false;
    label.classList.toggle("error", failed.length > 0);
    let text = `Finished processing ${completed} file(s).`;
    if (failed.length) {
      text += `\n${failed.length} file(s) failed (they stay queued so you can retry):\n` +
        failed.map((f) => `${labelFor(f.id)} — ${f.error}`).join("\n") +
        "\nDetails are in the server's error log.";
    }
    label.textContent = text;
  } else {
    label.hidden = true;
  }

  if (UP.wasRunning && !running) {                      // a run just finished
    setDropText(UP.idleText);
    loadDashboardData();                                // new results are in
  }
  UP.wasRunning = running;
}

async function refreshQueue() {
  if (UP.pass === null) return;          // "" is valid when no passcode is required
  let delay = 10000;
  try {
    const res = await api("./api/queue");
    if (res.status === 401 || res.status === 403) {
      showUploadPanel(false);
      $("unlock-msg").textContent = "Session expired. Enter the passcode again.";
      return;
    }
    if (res.ok) {
      const data = await res.json();
      renderQueue(data);
      if (data.state === "running") delay = 1000;
    }
  } catch { /* server briefly unreachable; try again */ }
  clearTimeout(UP.timer);
  UP.timer = setTimeout(refreshQueue, delay);
}

async function tryUnlock(pass, silent) {
  const msg = $("unlock-msg");
  UP.pass = pass;
  let res;
  try {
    res = await api("./api/queue");
  } catch {
    UP.pass = null;
    if (!silent) msg.textContent = "Couldn't reach the server.";
    return;
  }

  if (res.status === 429) {
    const j = await res.json().catch(() => ({}));
    UP.pass = null;
    if (!silent) msg.textContent = `Too many attempts. Try again in ${j.retryAfter || 60}s.`;
    return;
  }
  if (!res.ok) {
    UP.pass = null;
    store.clear();
    if (!silent) msg.textContent = res.status === 401 ? "Incorrect passcode." : "Uploads are unavailable right now.";
    return;
  }

  store.set(pass);
  msg.textContent = "";
  $("passcode").value = "";
  showUploadPanel(true);
  UP.pass = pass;
  renderQueue(await res.json());
  clearTimeout(UP.timer);
  UP.timer = setTimeout(refreshQueue, 1000);
}

async function uploadFiles(files, skippedFolders = 0) {
  if (!files.length || UP.uploading) return;
  UP.uploading = true;
  $("start-btn").disabled = true;
  $("dropzone").classList.add("disabled");

  let sent = 0;
  const problems = [];
  if (skippedFolders) problems.push(`${skippedFolders} folder(s) skipped (drop files, not folders)`);

  for (let i = 0; i < files.length; i++) {
    const file = files[i];
    if (!/\.pdf$/i.test(file.name)) { problems.push(`Only PDFs are accepted: ${file.name}`); continue; }
    if (file.size === 0) { problems.push(`Skipped empty file: ${file.name}`); continue; }
    if (UP.max && file.size > UP.max) {
      problems.push(`Too large (max ${fmtBytes(UP.max)}): ${file.name}`);
      continue;
    }

    setDropText(`Uploading ${i + 1} of ${files.length}…`);
    try {
      const res = await api("./api/upload", {
        method: "POST",
        headers: {
          "X-Filename": encodeURIComponent(file.name),
          "Content-Type": "application/octet-stream"
        },
        body: file
      });
      if (res.status === 201) {
        const j = await res.json();
        UP.names.set(j.id, file.name);
        sent++;
      } else {
        const j = await res.json().catch(() => ({}));
        problems.push(`${file.name}: ${j.error || `HTTP ${res.status}`}`);
      }
    } catch {
      problems.push(`${file.name}: upload failed`);
    }
  }

  UP.uploading = false;
  $("dropzone").classList.remove("disabled");
  setDropText(problems.length
    ? `${sent ? `${sent} queued — ` : ""}${problems[0]}`
    : `Ready: ${sent} file(s) queued`);
  refreshQueue();
}

async function startProcessing() {
  $("start-btn").disabled = true;
  try {
    const res = await api("./api/start", { method: "POST" });
    if (!res.ok) {
      const j = await res.json().catch(() => ({}));
      setDropText(j.error || "Couldn't start processing");
    }
  } catch {
    setDropText("Couldn't reach the server.");
  }
  refreshQueue();
}

function initUpload() {
  if (location.protocol !== "https:") {
    $("upload-insecure").hidden = false;
    $("unlock-form").hidden = true;
    $("upload-security").textContent = "Unavailable";
    return;
  }
  $("upload-security").textContent = "Encrypted connection";

  $("unlock-form").addEventListener("submit", (e) => {
    e.preventDefault();
    $("unlock-msg").textContent = "";
    const pass = $("passcode").value.trim();
    if (pass) tryUnlock(pass, false);
  });

  $("lock-btn").addEventListener("click", () => {
    showUploadPanel(false);
    $("unlock-msg").textContent = "";
  });

  $("start-btn").addEventListener("click", startProcessing);

  const zone = $("dropzone");
  const input = $("file-input");
  const blocked = () => zone.classList.contains("disabled");

  zone.addEventListener("click", () => { if (!blocked()) input.click(); });
  zone.addEventListener("keydown", (e) => {
    if ((e.key === "Enter" || e.key === " ") && !blocked()) { e.preventDefault(); input.click(); }
  });
  input.addEventListener("change", () => {
    uploadFiles([...input.files]);
    input.value = "";
  });

  zone.addEventListener("dragover", (e) => {
    e.preventDefault();
    if (blocked()) return;
    zone.classList.add("over");
    setDropText("Release to add these files");
  });
  zone.addEventListener("dragleave", () => {
    zone.classList.remove("over");
    setDropText(UP.idleText);
  });
  zone.addEventListener("drop", (e) => {
    e.preventDefault();
    zone.classList.remove("over");
    if (blocked()) { setDropText(UP.idleText); return; }

    const files = [];
    let folders = 0;
    for (const item of e.dataTransfer.items || []) {
      if (item.kind !== "file") continue;
      const entry = item.webkitGetAsEntry ? item.webkitGetAsEntry() : null;
      if (entry && entry.isDirectory) { folders++; continue; }
      const f = item.getAsFile();
      if (f) files.push(f);
    }
    uploadFiles(files, folders);
  });

  // Stop the browser from navigating to a file dropped outside the drop zone
  for (const type of ["dragover", "drop"]) {
    window.addEventListener(type, (e) => { if (!zone.contains(e.target)) e.preventDefault(); });
  }

  // Ask the server whether a passcode is needed; if not, go straight to the drop zone.
  fetch("./api/config", { cache: "no-store" })
    .then((r) => r.json())
    .then((cfg) => {
      if (cfg.passcodeRequired === false) {
        $("unlock-form").hidden = true;
        $("lock-btn").hidden = true;
        tryUnlock("", true);
        return;
      }
      const saved = store.get();
      if (saved) tryUnlock(saved, true);
    })
    .catch(() => { /* leave the unlock form showing */ });
}

/* ---------- Boot ---------- */
loadDashboardData();
if (CONFIG.refreshSeconds > 0) {
  setInterval(loadDashboardData, CONFIG.refreshSeconds * 1000);
}
initUpload();
