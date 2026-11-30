"use strict";

const byId = (id) => document.getElementById(id);
const format = new Intl.NumberFormat("ro-RO");
const history = [];
let previous = null;
let interrupted = false;

function renderDomains(id, domains) {
  const rows = domains.map(([domain, count]) => {
    const row = document.createElement("tr");
    const name = document.createElement("td");
    const number = document.createElement("td");
    name.textContent = domain;
    number.textContent = format.format(count);
    row.append(name, number);
    return row;
  });
  if (!rows.length) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 2;
    cell.className = "empty";
    cell.textContent = "Nicio cerere inca.";
    row.append(cell);
    rows.push(row);
  }
  byId(id).replaceChildren(...rows);
}

function renderChart() {
  const peak = Math.max(1, ...history.map((point) => point.total));
  for (const key of ["total", "blocked"]) {
    byId(`${key}-line`).setAttribute("points", history.map((point, index) => {
      const x = 720 - (history.length - 1 - index) * 720 / 59;
      return `${x.toFixed(1)},${(155 - point[key] / peak * 135).toFixed(1)}`;
    }).join(" "));
  }
  byId("chart-scale").textContent = `Varf: ${format.format(peak)} cereri / esantion`;
}

function render(snap) {
  const c = snap.counters;
  for (const [key, count] of Object.entries(c)) {
    const target = byId(`count-${key}`);
    target.textContent = format.format(count);
    if (["error", "rate_limited", "overloaded"].includes(key)) {
      target.classList.toggle("warning", count > 0);
    }
  }
  const percent = c.total ? c.blocked / c.total * 100 : 0;
  byId("blocked-percent").textContent = `${percent.toFixed(1)}%`;
  byId("blocked-progress").value = percent;
  const seconds = snap.uptime_seconds;
  byId("uptime").textContent =
    `${Math.floor(seconds / 3600)}h ${Math.floor(seconds % 3600 / 60)}m ${seconds % 60}s`;
  renderDomains("blocked-domains", snap.blocked_domains);
  renderDomains("top-domains", snap.top_domains);

  const now = performance.now();
  const reset = previous && (seconds < previous.uptime || c.total < previous.total);
  if (reset) history.length = 0;
  if (previous && !reset && !interrupted) {
    const total = c.total - previous.total;
    history.push({ total, blocked: Math.max(0, c.blocked - previous.blocked) });
    if (history.length > 60) history.shift();
    byId("query-rate").textContent = (total / ((now - previous.time) / 1000)).toFixed(1);
    renderChart();
  } else {
    byId("query-rate").textContent = "--";
    if (reset) {
      byId("total-line").setAttribute("points", "");
      byId("blocked-line").setAttribute("points", "");
      byId("chart-scale").textContent = "Server repornit. Se colecteaza date...";
    }
  }
  previous = { total: c.total, blocked: c.blocked, uptime: seconds, time: now };
}

async function refresh() {
  try {
    const response = await fetch("/api/stats", {
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    render(await response.json());
    interrupted = false;
    byId("connection").textContent = "Conectat live";
    byId("connection").className = "online";
    byId("updated").textContent = `Actualizat la ${new Date().toLocaleTimeString("ro-RO")}`;
    byId("fetch-error").hidden = true;
  } catch (error) {
    interrupted = true;
    byId("connection").textContent = "Conexiune intrerupta";
    byId("connection").className = "offline";
    byId("query-rate").textContent = "--";
    byId("fetch-error").textContent =
      `Statisticile nu pot fi actualizate (${error.message}). ` +
      "Datele afisate sunt cele de la ultima actualizare reusita. Reincercare automata.";
    byId("fetch-error").hidden = false;
  } finally {
    setTimeout(refresh, 2000);
  }
}

refresh();
