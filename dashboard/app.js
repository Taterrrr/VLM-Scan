/* ==========================================================
   Claims Monitor — data loading & rendering
   Edit CONFIG below when the JSON filename or keys change.
   ========================================================== */

const CONFIG = {
  // File to read (must live in the same folder as index.html)
  jsonFilename: "./data.json",

  // Keys inside the JSON file
  fields: {
    paymentsMissing: "totalPaymentsMissing",
    flaggedFields:   "numberOfFlaggedFields",
    claimsProcessed: "totalClaimsProcessed",
    lastUpdated:     "lastUpdated"          // optional; falls back to file's Last-Modified
  },

  // Re-read the JSON every N seconds (0 = disable auto-refresh)
  refreshSeconds: 30,

  currency: "USD",
  locale: undefined                          // undefined = browser default
};

/* ---------- Helpers ---------- */
const $ = (id) => document.getElementById(id);

const fmtCurrency = (n) =>
  new Intl.NumberFormat(CONFIG.locale, { style: "currency", currency: CONFIG.currency }).format(n);

const fmtNumber = (n) =>
  new Intl.NumberFormat(CONFIG.locale).format(n);

function setStatus(state, text) {
  $("status").dataset.state = state;
  $("status-text").textContent = text;
}

function showError(message) {
  const banner = $("error-banner");
  banner.textContent = message;
  banner.hidden = !message;
}

/* ---------- Rendering ---------- */
function renderBreakdown(flagged) {
  const list = $("breakdown-list");
  list.replaceChildren();

  // Supports an object { "Type": count } or an array of { name, count }
  let entries = [];
  if (Array.isArray(flagged)) {
    entries = flagged.map((item) => [item.name ?? item.type ?? "Unknown", Number(item.count ?? 0)]);
  } else if (flagged && typeof flagged === "object") {
    entries = Object.entries(flagged).map(([k, v]) => [k, Number(v)]);
  }

  const total = entries.reduce((sum, [, c]) => sum + c, 0);
  const max = Math.max(...entries.map(([, c]) => c), 1);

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

  // Largest first
  entries.sort((a, b) => b[1] - a[1]);

  for (const [name, count] of entries) {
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
    list.appendChild(li);

    // Animate in on next frame
    requestAnimationFrame(() => { fill.style.width = `${(count / max) * 100}%`; });
  }
}

function render(data, lastModifiedHeader) {
  const f = CONFIG.fields;

  const payments = Number(data[f.paymentsMissing]);
  const claims = Number(data[f.claimsProcessed]);

  $("kpi-payments").textContent = Number.isFinite(payments) ? fmtCurrency(payments) : "—";
  $("kpi-claims").textContent = Number.isFinite(claims) ? fmtNumber(claims) : "—";

  renderBreakdown(data[f.flaggedFields]);

  const stamp = data[f.lastUpdated] || lastModifiedHeader;
  $("last-updated").textContent = stamp ? new Date(stamp).toLocaleString() : "—";
  $("data-source").textContent = CONFIG.jsonFilename.replace("./", "");
}

/* ---------- Loading ---------- */
async function loadDashboardData() {
  try {
    // cache: "no-store" so edits to the JSON show up on refresh
    const response = await fetch(CONFIG.jsonFilename, { cache: "no-store" });
    if (!response.ok) {
      throw new Error(`HTTP ${response.status} while loading ${CONFIG.jsonFilename}`);
    }

    const data = await response.json();
    render(data, response.headers.get("Last-Modified"));

    showError("");
    setStatus("online", "System Online");
  } catch (error) {
    console.error("Dashboard loading error:", error);
    setStatus("error", "Data unavailable");
    showError(
      `Couldn't load ${CONFIG.jsonFilename}. Make sure the page is served over HTTP ` +
      `(not opened as a file) and the JSON file is in the same folder. (${error.message})`
    );
  }
}

loadDashboardData();
if (CONFIG.refreshSeconds > 0) {
  setInterval(loadDashboardData, CONFIG.refreshSeconds * 1000);
}
