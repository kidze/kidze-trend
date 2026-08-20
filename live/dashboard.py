"""kidze-trend ops dashboard — OWN service on 127.0.0.1:8788 (kidze-td owns :8787; never shared).
Stdlib-only HTTP server; reads live/state/* + engine.log tail; zero exchange/network calls, so it
can never affect the book. Run standalone (python live/dashboard.py) or as the NSSM service
`kidze-trend-dashboard`.
Palette: dataviz reference instance, dark mode (series #3987e5 + status roles validated 2026-08-21).
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, r"C:\kidze-trend\live")
import config as CFG                    # noqa: E402
import ledger                           # noqa: E402

HOST, PORT = "127.0.0.1", CFG.DASH_PORT


def snapshot():
    state_p = os.path.join(CFG.STATE_DIR, "state.json")
    health_p = os.path.join(CFG.STATE_DIR, "health.json")
    state = {}
    health = {}
    for p, dst in ((state_p, "state"), (health_p, "health")):
        try:
            if os.path.exists(p):
                with open(p, encoding="utf-8") as f:
                    d = json.load(f)
                if dst == "state":
                    state = d
                else:
                    health = d
        except (OSError, json.JSONDecodeError):
            pass
    log_tail = []
    lp = os.path.join(CFG.LOG_DIR, "engine.log")
    try:
        if os.path.exists(lp):
            with open(lp, encoding="utf-8", errors="replace") as f:
                log_tail = [ln.rstrip("\n") for ln in f.readlines()[-40:]]
    except OSError:
        pass
    return {
        "strategy": CFG.STRATEGY_NAME,
        "mode": state.get("mode", CFG.MODE),
        "state": state,
        "health": health,
        "equity_series": ledger.read_jsonl(ledger.EQUITY),
        "fills": ledger.read_jsonl(ledger.FILLS, last_n=60),
        "log_tail": log_tail,
        "universe": CFG.UNIVERSE,
        "recommended_deposit": "floor $2,500 · recommended $5,000-$12,000 · cap ~$15,000",
    }


PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>kidze-trend — ops</title>
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; margin: 0; }
  body { background:#0d0d0d; color:#ffffff; font:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif; padding:20px; }
  .wrap { max-width: 1060px; margin: 0 auto; display: grid; gap: 14px; }
  .card { background:#1a1a19; border:1px solid rgba(255,255,255,0.10); border-radius:10px; padding:14px 16px; }
  h1 { font-size:16px; font-weight:600; }
  h2 { font-size:13px; font-weight:600; color:#c3c2b7; margin-bottom:8px; }
  .muted { color:#898781; } .sec { color:#c3c2b7; }
  .row { display:flex; gap:14px; flex-wrap:wrap; align-items:baseline; }
  .tiles { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:14px; }
  .tile .v { font-size:26px; font-weight:650; margin-top:2px; }
  .tile .s { font-size:12px; color:#898781; }
  .chip { display:inline-flex; align-items:center; gap:6px; padding:2px 10px; border-radius:999px;
          font-size:12px; font-weight:600; border:1px solid rgba(255,255,255,0.10); }
  table { width:100%; border-collapse:collapse; font-variant-numeric: tabular-nums; }
  th { text-align:right; font-size:11px; color:#898781; font-weight:500; padding:4px 8px;
       border-bottom:1px solid #2c2c2a; }
  th:first-child, td:first-child { text-align:left; }
  td { text-align:right; padding:4px 8px; border-bottom:1px solid #232322; }
  .pos { color:#0ca30c; } .neg { color:#d03b3b; }
  svg text { font:11px system-ui,sans-serif; fill:#898781; }
  #tip { position:fixed; display:none; background:#1a1a19; border:1px solid rgba(255,255,255,0.18);
         border-radius:8px; padding:8px 10px; font-size:12px; pointer-events:none; z-index:9;
         font-variant-numeric: tabular-nums; }
  pre { font:11px/1.5 Consolas,monospace; color:#c3c2b7; overflow-x:auto; }
  .banner { border-radius:8px; padding:8px 12px; font-weight:600; display:none; }
</style></head><body>
<div class="wrap">
  <div class="row" style="justify-content:space-between">
    <h1>kidze-trend · TOP-20 ensemble · 12 majors</h1>
    <div class="row"><span id="modechip" class="chip"></span><span id="health" class="chip"></span>
    <span class="muted" id="upd"></span></div>
  </div>
  <div id="alert" class="banner card"></div>
  <div class="tiles">
    <div class="card tile"><div class="s">Equity (paper)</div><div class="v" id="t_eq">—</div>
      <div class="s" id="t_eq2"></div></div>
    <div class="card tile"><div class="s">Total P&amp;L</div><div class="v" id="t_pnl">—</div>
      <div class="s" id="t_pnl2"></div></div>
    <div class="card tile"><div class="s">Bull gate</div><div class="v" id="t_gate">—</div>
      <div class="s">cells on / 20</div></div>
    <div class="card tile"><div class="s">Gross exposure</div><div class="v" id="t_gross">—</div>
      <div class="s" id="t_gross2"></div></div>
  </div>
  <div class="card"><h2>Equity curve — paper book, daily marks</h2>
    <div id="chart"></div></div>
  <div class="card"><h2>Bull gate by SMA window (yesterday's BTC close vs SMA — engine convention)</h2>
    <table id="gates"></table></div>
  <div class="card"><h2>Positions</h2><table id="positions"></table></div>
  <div class="card"><h2>Recent fills</h2><table id="fills"></table></div>
  <div class="card"><h2>Daily runs (equity ledger — table view of the chart)</h2><table id="eqtab"></table></div>
  <div class="card"><h2>Engine log tail</h2><pre id="log"></pre></div>
  <div class="muted" id="foot"></div>
</div>
<div id="tip"></div>
<script>
const $ = id => document.getElementById(id);
const usd = v => (v==null||isNaN(v)) ? "—" : (v<0?"-$":"$") + Math.abs(v).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2});
const pct = v => (v>=0?"+":"") + (100*v).toFixed(2) + "%";
const cls = v => v >= 0 ? "pos" : "neg";

function chip(el, txt, color, icon) {
  el.textContent = icon + " " + txt; el.style.color = color; el.style.display = "inline-flex";
}

function render(d) {
  const st = d.state || {}, h = d.health || {}, eq = d.equity_series || [];
  chip($("modechip"), d.mode === "PAPER" ? "PAPER (fake money)" : "REAL (live money)",
       d.mode === "PAPER" ? "#3987e5" : "#fab219", d.mode === "PAPER" ? "✓" : "⚠");
  const ageH = h.ts ? (Date.now() - Date.parse(h.ts)) / 3.6e6 : Infinity;
  let s = h.status || "unknown", col = "#898781", ic = "•";
  if (s === "ok" || s === "noop") { col = "#0ca30c"; ic = "✓"; }
  if (s === "abort") { col = "#ec835a"; ic = "⚠"; }
  if (s === "error") { col = "#d03b3b"; ic = "✕"; }
  if (ageH > 26) { s = "STALE " + (isFinite(ageH) ? Math.floor(ageH) + "h" : "(never ran)"); col = "#fab219"; ic = "⚠"; }
  chip($("health"), "engine " + s + (h.run_date ? " · " + h.run_date : ""), col, ic);
  const al = $("alert");
  if (s.startsWith("STALE") || h.status === "error" || h.status === "abort") {
    al.style.display = "block"; al.style.color = col;
    al.textContent = ic + " engine " + s + (h.message ? " — " + h.message : "");
  } else { al.style.display = "none"; }

  const last = eq.length ? eq[eq.length-1] : null;
  const start = eq.length ? eq[0] : null;
  $("t_eq").textContent = usd(last ? last.equity_usd : st.equity_usd);
  $("t_eq2").textContent = last && last.cash_usd != null ?
      "cash " + usd(last.cash_usd) + " · unreal " + usd(last.unrealized_usd) : "";
  if (last && start) {
    const pnl = last.equity_usd - start.equity_usd;
    $("t_pnl").textContent = usd(pnl); $("t_pnl").className = "v " + cls(pnl);
    $("t_pnl2").textContent = pct(pnl / start.equity_usd) + " since " + start.date;
  }
  const dg = st.last_diag || {};
  $("t_gate").textContent = (dg.cells_on != null ? dg.cells_on : "—") + " / " + (dg.cells_total || 20);
  $("t_gross").textContent = last ? usd(last.gross_usd) : "—";
  $("t_gross2").textContent = dg.gross != null ? "target " + (100*dg.gross).toFixed(1) + "% of equity" : "";

  const gd = st.gate_detail || {};
  $("gates").innerHTML = "<tr><th>SMA window</th><th>cells</th><th>Mayer (close/SMA)</th><th>state</th></tr>" +
    Object.keys(gd).sort((a,b)=>a-b).map(k => {
      const g = gd[k];
      return `<tr><td>SMA ${k}</td><td>${g.cells}</td><td>${g.mm==null?"—":g.mm.toFixed(4)}</td>` +
             `<td style="color:${g.on?"#0ca30c":"#898781"}">${g.on?"✓ ON":"— off"}</td></tr>`;
    }).join("");

  const pd = st.positions_detail || {}, tg = st.targets || {};
  const syms = [...new Set([...Object.keys(pd), ...Object.keys(tg)])].sort();
  $("positions").innerHTML = "<tr><th>symbol</th><th>side</th><th>qty</th><th>avg px</th>" +
    "<th>mark</th><th>notional</th><th>target w</th><th>unreal P&L</th></tr>" +
    (syms.length ? syms.map(sy => {
      const p = pd[sy] || {}, w = tg[sy];
      const side = p.qty > 0 ? "L" : p.qty < 0 ? "S" : "—";
      return `<tr><td>${sy.replace("USDT","")}</td><td>${side}</td>` +
        `<td>${p.qty!=null?p.qty.toFixed(5):"—"}</td><td>${p.avg_px!=null?p.avg_px.toLocaleString():"—"}</td>` +
        `<td>${p.mark!=null?p.mark.toLocaleString():"—"}</td><td>${usd(p.notional_usd)}</td>` +
        `<td>${w!=null?(100*w).toFixed(2)+"%":"—"}</td>` +
        `<td class="${cls(p.upnl_usd||0)}">${usd(p.upnl_usd)}</td></tr>`;
    }).join("") : "<tr><td colspan=8 class='muted'>flat — no positions</td></tr>");

  $("fills").innerHTML = "<tr><th>time (UTC)</th><th>symbol</th><th>delta</th><th>price</th>" +
    "<th>cost</th><th>realized</th><th>mode</th></tr>" +
    ((d.fills||[]).slice().reverse().map(f =>
      `<tr><td>${(f.ts||"").replace("T"," ").replace("Z","")}</td><td>${(f.sym||"").replace("USDT","")}</td>` +
      `<td class="${cls(f.delta_usd)}">${usd(f.delta_usd)}</td><td>${f.price!=null?f.price.toLocaleString():"—"}</td>` +
      `<td>${usd(f.cost_usd)}</td><td class="${cls(f.realized_usd||0)}">${usd(f.realized_usd)}</td>` +
      `<td>${f.err?("⚠ "+f.err):(f.mode||"")}</td></tr>`).join("") || "<tr><td colspan=7 class='muted'>none yet</td></tr>");

  $("eqtab").innerHTML = "<tr><th>date</th><th>equity</th><th>gross</th><th>cells</th>" +
    "<th>orders</th><th>turnover</th><th>errors</th></tr>" +
    (eq.slice(-14).reverse().map(r =>
      `<tr><td>${r.date}</td><td>${usd(r.equity_usd)}</td><td>${usd(r.gross_usd)}</td>` +
      `<td>${r.cells_on}/${r.cells_total}</td><td>${r.n_orders}</td><td>${usd(r.turnover_usd)}</td>` +
      `<td>${r.n_order_errors||0}</td></tr>`).join("") || "<tr><td colspan=7 class='muted'>no runs yet</td></tr>");

  $("log").textContent = (d.log_tail||[]).join("\\n") || "(empty)";
  $("foot").textContent = "universe: " + d.universe.map(u=>u.replace("USDT","")).join(" ") +
      " · deposit: " + d.recommended_deposit + " · paper P&L = price + costs, funding excluded";
  drawChart(eq);
  $("upd").textContent = "updated " + new Date().toLocaleTimeString();
}

let CPTS = [];
function drawChart(eq) {
  const el = $("chart"), W = el.clientWidth || 1000, H = 220, L = 64, R = 16, T = 12, B = 26;
  if (!eq.length) { el.innerHTML = "<div class='muted'>no equity history yet — first run pending</div>"; return; }
  const ys = eq.map(r => r.equity_usd), n = ys.length;
  let lo = Math.min(...ys), hi = Math.max(...ys);
  if (hi - lo < 1e-9) { lo -= 1; hi += 1; }
  const pad = (hi - lo) * 0.08; lo -= pad; hi += pad;
  const X = i => L + (n === 1 ? (W-L-R)/2 : i * (W-L-R) / (n-1));
  const Y = v => T + (H-T-B) * (1 - (v-lo)/(hi-lo));
  CPTS = eq.map((r,i) => ({x:X(i), y:Y(r.equity_usd), r}));
  let g = "";
  const ticks = 4;
  for (let i = 0; i <= ticks; i++) {
    const v = lo + (hi-lo)*i/ticks, y = Y(v);
    g += `<line x1="${L}" x2="${W-R}" y1="${y}" y2="${y}" stroke="#2c2c2a" stroke-width="1"/>` +
         `<text x="${L-8}" y="${y+4}" text-anchor="end">${Math.round(v).toLocaleString()}</text>`;
  }
  const step = Math.max(1, Math.floor(n / 5));
  for (let i = 0; i < n; i += step)
    g += `<text x="${X(i)}" y="${H-8}" text-anchor="middle">${eq[i].date.slice(5)}</text>`;
  const path = CPTS.map((p,i) => (i?"L":"M") + p.x.toFixed(1) + " " + p.y.toFixed(1)).join(" ");
  const lastP = CPTS[n-1];
  el.innerHTML = `<svg id="svg" width="${W}" height="${H}">
    <line x1="${L}" x2="${W-R}" y1="${H-B}" y2="${H-B}" stroke="#383835" stroke-width="1"/>${g}
    <path d="${path}" fill="none" stroke="#3987e5" stroke-width="2" stroke-linejoin="round"/>
    <circle cx="${lastP.x}" cy="${lastP.y}" r="4" fill="#3987e5" stroke="#1a1a19" stroke-width="2"/>
    <text x="${Math.min(lastP.x+8, W-70)}" y="${lastP.y-8}" fill="#c3c2b7">${usd(lastP.r.equity_usd)}</text>
    <line id="xh" y1="${T}" y2="${H-B}" stroke="#898781" stroke-width="1" style="display:none"/>
  </svg>`;
  const svg = $("svg"), tip = $("tip"), xh = $("xh");
  svg.onmousemove = e => {
    const bx = svg.getBoundingClientRect(), mx = e.clientX - bx.left;
    let best = CPTS[0];
    for (const p of CPTS) if (Math.abs(p.x-mx) < Math.abs(best.x-mx)) best = p;
    xh.setAttribute("x1", best.x); xh.setAttribute("x2", best.x); xh.style.display = "";
    const prev = CPTS[Math.max(0, CPTS.indexOf(best)-1)].r.equity_usd;
    const dpnl = best.r.equity_usd - prev;
    tip.style.display = "block";
    tip.style.left = Math.min(e.clientX + 14, innerWidth - 190) + "px";
    tip.style.top = (e.clientY + 14) + "px";
    tip.innerHTML = `<b>${best.r.date}</b><br>equity ${usd(best.r.equity_usd)}<br>` +
      `day <span class="${cls(dpnl)}">${usd(dpnl)}</span> · cells ${best.r.cells_on}/${best.r.cells_total}`;
  };
  svg.onmouseleave = () => { tip.style.display = "none"; xh.style.display = "none"; };
}

async function tick() {
  try {
    const d = await (await fetch("/api/data")).json();
    render(d);
  } catch (e) {
    chip($("health"), "dashboard fetch failed", "#d03b3b", "✕");
  }
}
tick(); setInterval(tick, 60000);
addEventListener("resize", () => tick());
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            if self.path.startswith("/api/data"):
                body = json.dumps(snapshot(), default=str).encode()
                ctype = "application/json"
            elif self.path == "/" or self.path.startswith("/index"):
                body = PAGE.encode()
                ctype = "text/html; charset=utf-8"
            else:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        except Exception as e:                             # noqa: BLE001
            try:
                err = json.dumps({"error": str(e)}).encode()
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(err)
            except OSError:
                pass

    def log_message(self, fmt, *args):                     # quiet server
        pass


if __name__ == "__main__":
    print(f"kidze-trend dashboard on http://{HOST}:{PORT}", flush=True)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
