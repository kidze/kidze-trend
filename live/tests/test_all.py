"""kidze-trend live test battery. Run: python tests/test_all.py
1. SIGNAL PARITY vs backtest (100 random days, exact match required)
2. LIVE-API PARITY (fresh Binance fetch vs parquet history overlap)
3. 90-DAY PAPER REPLAY in a bull window (trades) + 2022 bear window (gate off -> flattens)
4. EDGE CASES: idempotency, stale data, NaN, crazy price, collision guard, tiny-delta skip
5. MIN-DEPOSIT STUDY (empirical, from ensemble weights over ~900 days)
6. PAPER BOOK ACCOUNTING: avg-cost fills, realized/unrealized P&L, MTM cost invariant
7. LEDGER: append/read, test-mode isolation (record=False writes nothing)
8. GATE DETAIL: parity with gate_on, cell counts
9. MODE GUARDS: REAL refuses without env/confirm (no network needed)
"""
import json
import os
import sys
import tempfile

import numpy as np
import pandas as pd

sys.path.insert(0, r"C:\kidze-trend\live")
sys.path.insert(0, r"C:\kidze-trend\scripts")
import config as CFG                      # noqa: E402
import ledger as LG                       # noqa: E402
import signals as SIG                     # noqa: E402
import engine as ENG                      # noqa: E402
from engine import AbortRun               # noqa: E402
from exchange import PaperExchange, LighterExchange, _apply_fill  # noqa: E402
import validate_v3 as BT                  # noqa: E402

PASS, FAIL = 0, 0


def check(name, ok, detail=""):
    global PASS, FAIL
    PASS += ok
    FAIL += (not ok)
    print(f"  {'PASS' if ok else '### FAIL'}  {name} {detail}", flush=True)


def load_daily_closes_from_parquet():
    cols = {}
    for s in CFG.UNIVERSE:
        k = pd.read_parquet(rf"C:\kidze-trend\data\raw\{s}_1h.parquet")
        cols[s] = (k.set_index(pd.to_datetime(k["open_time"], unit="ms", utc=True))["close"]
                   .resample("1D").last())
    return pd.DataFrame(cols).sort_index()


def backtest_reference_targets(C, Cff, CUM, day):
    """Ensemble targets per the BACKTEST code path (validate_v3 weights x gates, averaged)."""
    btc = Cff["BTCUSDT"]
    agg = {s: 0.0 for s in CFG.UNIVERSE}
    t = C.index.get_loc(day)
    for (L, n, sma) in CFG.TOP20:
        mm = (btc / btc.rolling(sma, min_periods=sma).mean()).shift(1)
        gate = bool(np.isfinite(mm.iloc[t]) and mm.iloc[t] >= 1.0)
        if not gate:
            continue
        W = BT_WCACHE[(L, n)]
        for s in CFG.UNIVERSE:
            agg[s] += W.iloc[t][s]
    return {s: v / len(CFG.TOP20) for s, v in agg.items() if abs(v / len(CFG.TOP20)) > 1e-12}


print("== setup: loading data & backtest weights (45 combos) ==", flush=True)
C, Cff, CUM = BT.load()
daily = load_daily_closes_from_parquet()
BT_WCACHE = {(L, n): BT.xs_weights(C, Cff, L, n)
             for (L, n) in {(L, n) for (L, n, _) in CFG.TOP20}}
print(f"   parquet daily panel {daily.shape}", flush=True)

# ---------- 1. SIGNAL PARITY ----------
print("== 1. signal parity vs backtest (100 random days) ==")
rng = np.random.default_rng(7)
days = pd.DatetimeIndex(sorted(rng.choice(C.index[900:-1], size=100, replace=False)))
worst = 0.0
bad_day = None
for d in days:
    ref = backtest_reference_targets(C, Cff, CUM, d)
    live, diag = SIG.ensemble_targets(daily.loc[:d])
    keys = set(ref) | set(live)
    diff = max((abs(ref.get(k, 0) - live.get(k, 0)) for k in keys), default=0.0)
    if diff > worst:
        worst, bad_day = diff, d
check("100-day exact parity", worst < 1e-9, f"(worst diff {worst:.2e} @ {bad_day})")

# ---------- 2. LIVE-API PARITY ----------
print("== 2. live Binance fetch parity ==")
try:
    api, last = SIG.fetch_daily_closes(days=CFG.FETCH_DAYS)   # engine-sized window, so the
    # informational diag below reflects real eligibility (MIN_HIST_D=180 needs >180d of history)
    # exclude the parquet's final 2 days (may be PARTIAL days from a mid-day download)
    overlap = api.index.intersection(daily.index[:-2])[-60:]
    rel = (api.loc[overlap] / daily.loc[overlap] - 1).abs()
    m = float(np.nanmax(rel.to_numpy()))
    check("API vs parquet closes (60d overlap)", m < 1e-6, f"(max rel diff {m:.2e})")
    check("API returns only CLOSED candles", last < pd.Timestamp.now(tz="UTC").normalize() + pd.Timedelta(0),
          f"(last={last.date()})")
    tgt_now, diag_now = SIG.ensemble_targets(api)
    print(f"   today's live diag: {diag_now} -> {len(tgt_now)} positions")
except Exception as e:  # noqa: BLE001
    check("live API fetch", False, str(e))

# ---------- 3. 90-DAY PAPER REPLAYS ----------
print("== 3. paper replays ==")


def replay(start, ndays, label):
    state = {"equity_usd": CFG.DEFAULT_EQUITY_USD}
    i0 = daily.index.get_loc(pd.Timestamp(start, tz="UTC"))
    n_orders = tot_turn = 0
    days_log = []                          # (cells_on, gross_after) per traded day
    for i in range(i0, min(i0 + ndays, len(daily))):
        window = daily.iloc[: i + 1]
        res = ENG.run_once(dry_run=True, closes_override=window, state_override=state)
        if res["status"].startswith("ok"):
            n_orders += len(res["orders"])
            tot_turn += sum(abs(o["delta_usd"]) for o in res["orders"])
            days_log.append((res["diag"]["cells_on"],
                             sum(abs(v) for v in state.get("positions_usd", {}).values())))
    gross = sum(abs(v) for v in state.get("positions_usd", {}).values())
    return state, n_orders, tot_turn, gross, days_log


st_bull, n_ord, turn, gross, _ = replay("2024-03-01", 90, "bull")
eq_final = float(st_bull["equity_usd"])
check("bull-window replay trades", n_ord > 50, f"({n_ord} orders, turnover ${turn:,.0f})")
check("bull-window gross sane vs FINAL equity", gross <= CFG.MAX_GROSS * eq_final * 1.01,
      f"(final gross ${gross:,.0f} vs equity ${eq_final:,.0f})")
check("bull-window equity moved (MTM alive)", abs(eq_final - CFG.DEFAULT_EQUITY_USD) > 1.0,
      f"(equity ${CFG.DEFAULT_EQUITY_USD:,.0f} -> ${eq_final:,.0f})")
avg_daily_turn = turn / 90 / CFG.DEFAULT_EQUITY_USD
print(f"   bull avg daily turnover: {avg_daily_turn:.1%} of start equity")

# 2022 bear: gate is off MOST days (fast SMA50/75 cells legitimately flicker on during the
# July relief rally). The invariant: EVERY gate-off day must end flat — residuals bounded by
# the tolerance band (12 syms x max($10, 0.4%*equity) threshold), observed exactly $0.
st_bear, n_ord2, turn2, gross2, dlog = replay("2022-06-01", 60, "bear-2022")
off_days = [g for c, g in dlog if c == 0]
check("bear-2022: every gate-off day flattens", len(off_days) >= 10 and max(off_days) < 250.0,
      f"({len(off_days)} gate-off days, max residual gross ${max(off_days):,.2f})")
on_days = [(c, g) for c, g in dlog if c > 0]
check("bear-2022: partial-gate days hold partial gross", all(g > 0 for c, g in on_days),
      f"({len(on_days)} partial days)")

# ---------- 4. EDGE CASES ----------
print("== 4. edge cases ==")
state = {"equity_usd": 5000.0}
w = daily.iloc[:1500]
r1 = ENG.run_once(dry_run=True, closes_override=w, state_override=state)
r2 = ENG.run_once(dry_run=True, closes_override=w, state_override=state)
check("idempotency (same-day rerun = noop)", r2["status"] == "noop")

try:
    bad = daily.iloc[:1500].copy()
    bad.iloc[-1, bad.columns.get_loc("BTCUSDT")] = bad.iloc[-2]["BTCUSDT"] * 1.6
    ENG.run_once(dry_run=True, closes_override=bad, state_override={"equity_usd": 5000.0})
    check("crazy-price abort", False)
except AbortRun as e:
    check("crazy-price abort", "implausible" in str(e))

try:
    bad = daily.iloc[:1500].copy()
    bad.iloc[-1] = np.nan
    bad.iloc[-2] = np.nan
    ENG.run_once(dry_run=True, closes_override=bad, state_override={"equity_usd": 5000.0})
    check("all-NaN abort", False)
except AbortRun:
    check("all-NaN abort", True)

try:
    ENG.run_once(dry_run=True, closes_override=daily.iloc[:1500],
                 state_override={"equity_usd": 5000.0,
                                 "paper": {"cash_usd": 5000.0,
                                           "positions": {"LUNAUSDT": {"qty": 100.0, "avg_px": 5.0}}}})
    check("collision guard (foreign position -> abort)", False)
except (AbortRun, RuntimeError) as e:
    check("collision guard (foreign position -> abort)",
          "COLLISION" in str(e) or "no finite mark" in str(e), f"({str(e)[:60]})")

state = {"equity_usd": 5000.0}
w2 = daily.iloc[:900]  # a bull-era day
res = ENG.run_once(dry_run=True, closes_override=w2, state_override=state)
if res["status"].startswith("ok") and res["orders"]:
    # rerun next day with nearly-identical positions -> most deltas should be skipped as tiny
    res2 = ENG.run_once(dry_run=True, closes_override=daily.iloc[:901], state_override=state)
    small_ok = all(abs(o["delta_usd"]) >= CFG.MIN_ORDER_USD - 1e-6
                   for o in res2.get("orders", []))
    check("tiny-delta skip respects min order/tolerance", small_ok,
          f"({len(res2.get('orders', []))} orders day2, {len(res2.get('skipped', []))} skipped)")
else:
    check("tiny-delta scenario ran", res["status"].startswith("ok"))

# ---------- 5. MIN-DEPOSIT STUDY ----------
print("== 5. empirical min-deposit study (ensemble weights, last ~900 days) ==")
wmins, wmeds, grosses, deltas = [], [], [], []
prev = {}
for i in range(len(daily) - 900, len(daily)):
    tgt, _ = SIG.ensemble_targets(daily.iloc[: i + 1])
    if tgt:
        ws = np.abs(list(tgt.values()))
        wmins.append(ws.min())
        wmeds.append(np.median(ws))
        grosses.append(ws.sum())
    allk = set(tgt) | set(prev)
    if prev or tgt:
        deltas.extend(abs(tgt.get(k, 0) - prev.get(k, 0)) for k in allk)
    prev = tgt
wmins, wmeds, deltas = np.array(wmins), np.array(wmeds), np.array([d for d in deltas if d > 1e-9])
min_w = wmins.min() if len(wmins) else np.nan
p5_w = np.percentile(wmins, 5) if len(wmins) else np.nan
med_delta = np.median(deltas) if len(deltas) else np.nan
dep_hold = CFG.MIN_ORDER_USD / min_w if min_w > 0 else np.nan
dep_typ = CFG.MIN_ORDER_USD / np.percentile(deltas, 25) if len(deltas) else np.nan
print(f"   days with positions: {len(wmins)}/900 | gross median {np.median(grosses):.2f}")
print(f"   smallest ensemble |weight| ever: {min_w:.4f} ({min_w:.2%}) | p5 {p5_w:.2%} | "
      f"median position weight {np.median(wmeds):.2%}")
print(f"   daily |weight-delta|: median {med_delta:.3%}, p25 {np.percentile(deltas,25):.3%}")
print(f"   -> deposit so EVERY position >= $10:      ${dep_hold:,.0f}")
print(f"   -> deposit so typical deltas tradeable:   ${dep_typ:,.0f}")
check("min-deposit computed", np.isfinite(dep_hold))

# ---------- 6. PAPER BOOK ACCOUNTING ----------
print("== 6. paper book accounting ==")
q, a, r = _apply_fill(0.0, 0.0, 2.0, 100.0)
check("open long", (q, a, r) == (2.0, 100.0, 0.0))
q, a, r = _apply_fill(2.0, 100.0, 2.0, 110.0)
check("add to long avgs up", q == 4.0 and abs(a - 105.0) < 1e-9 and r == 0.0)
q, a, r = _apply_fill(4.0, 105.0, -1.0, 120.0)
check("partial close realizes", q == 3.0 and a == 105.0 and abs(r - 15.0) < 1e-9)
q, a, r = _apply_fill(3.0, 105.0, -3.0, 90.0)
check("full close realizes loss", q == 0.0 and abs(r - (-45.0)) < 1e-9)
q, a, r = _apply_fill(2.0, 100.0, -5.0, 110.0)
check("flip long->short", q == -3.0 and a == 110.0 and abs(r - 20.0) < 1e-9)
q, a, r = _apply_fill(-2.0, 100.0, 1.0, 90.0)
check("short buyback realizes gain", q == -1.0 and a == 100.0 and abs(r - 10.0) < 1e-9)

px0 = {"BTCUSDT": 100.0, "ETHUSDT": 10.0}
st = {"equity_usd": 5000.0}
pb = PaperExchange(st, record=False)
pb.mark_to_market(px0)
check("paper seed equity", pb.get_equity_usd() == 5000.0)
f1 = pb.order_delta_usd("BTCUSDT", 1000.0, 100.0)     # long $1000 @ 100
f2 = pb.order_delta_usd("ETHUSDT", -500.0, 10.0)      # short $500 @ 10
cost = (1000 + 500) * CFG.PAPER_COST_FRAC
check("fill-instant equity = start - costs", abs(pb.get_equity_usd() - (5000 - cost)) < 1e-9,
      f"(equity {pb.get_equity_usd():.4f})")
pb.mark_to_market({"BTCUSDT": 110.0, "ETHUSDT": 9.0})  # BTC +10%, ETH -10% (short wins)
exp_upnl = 10.0 * 10 + (-50.0) * (9.0 - 10.0)          # qty 10 BTC * +10  +  qty -50 ETH * -1
check("MTM unrealized P&L", abs(pb.unrealized_usd() - exp_upnl) < 1e-9,
      f"(upnl {pb.unrealized_usd():.2f} = +100 +50)")
check("MTM equity", abs(pb.get_equity_usd() - (5000 - cost + 150.0)) < 1e-9)
f3 = pb.order_delta_usd("BTCUSDT", -1100.0, 110.0)     # close the BTC long at 110
check("close realizes into cash", abs(f3["realized_usd"] - 100.0) < 1e-6
      and "BTCUSDT" not in pb.paper["positions"])
eq_pre = pb.get_equity_usd()
pb.mark_to_market({"BTCUSDT": 55.0, "ETHUSDT": 9.0})   # BTC halves AFTER we're flat BTC
check("flat position immune to marks", abs(pb.get_equity_usd() - eq_pre) < 1e-9)

# ---------- 7. LEDGER ----------
print("== 7. ledger ==")
tmpdir = tempfile.mkdtemp(prefix="trend-ledger-")
orig_fills, orig_eq = LG.FILLS, LG.EQUITY
try:
    LG.FILLS = os.path.join(tmpdir, "fills.jsonl")
    LG.EQUITY = os.path.join(tmpdir, "equity.jsonl")
    st2 = {"equity_usd": 1000.0}
    pb2 = PaperExchange(st2, record=True)
    pb2.mark_to_market({"BTCUSDT": 100.0})
    pb2.order_delta_usd("BTCUSDT", 200.0, 100.0)
    rows = LG.read_jsonl(LG.FILLS)
    check("record=True appends fill", len(rows) == 1 and rows[0]["sym"] == "BTCUSDT"
          and rows[0]["mode"] == "PAPER")
    pb3 = PaperExchange({"equity_usd": 1000.0}, record=False)
    pb3.mark_to_market({"BTCUSDT": 100.0})
    pb3.order_delta_usd("BTCUSDT", 200.0, 100.0)
    check("record=False writes nothing", len(LG.read_jsonl(LG.FILLS)) == 1)
    LG.append_equity({"date": "2026-08-21", "equity_usd": 1234.5})
    got = LG.read_jsonl(LG.EQUITY)
    check("equity ledger roundtrip", len(got) == 1 and got[0]["equity_usd"] == 1234.5
          and "ts" in got[0])
    with open(LG.FILLS, "a", encoding="utf-8") as fh:
        fh.write('{"torn": ')                              # simulate crash mid-line
    check("torn line tolerated", len(LG.read_jsonl(LG.FILLS)) == 1)
finally:
    LG.FILLS, LG.EQUITY = orig_fills, orig_eq

# ---------- 8. GATE DETAIL ----------
print("== 8. gate detail ==")
gd = SIG.gate_detail(daily)
smas = sorted({sma for (_, _, sma) in CFG.TOP20})
check("gate_detail covers all windows", sorted(gd) == smas, f"({sorted(gd)})")
check("gate_detail cell counts sum to 20", sum(v["cells"] for v in gd.values()) == 20)
Cffd = daily.ffill()
agree = all(gd[sma]["on"] == SIG.gate_on(Cffd, sma, len(Cffd) - 1) for sma in smas)
check("gate_detail parity with gate_on", agree,
      f"({ {s: (v['mm'], v['on']) for s, v in gd.items()} })")

# ---------- 9. MODE GUARDS (no network) ----------
print("== 9. mode guards ==")
check("config mode is PAPER for shadow", CFG.MODE == "PAPER", f"(MODE={CFG.MODE})")
_orig_env = CFG.ENV_FILE
try:
    CFG.ENV_FILE = os.path.join(tmpdir, "empty.env")       # no env file at all
    try:
        LighterExchange(read_only=True)
        check("REAL read-only refuses without account index", False)
    except RuntimeError as e:
        check("REAL read-only refuses without account index", "ACCOUNT_INDEX" in str(e))
    with open(CFG.ENV_FILE, "w", encoding="utf-8") as fh:
        fh.write("TREND_LIGHTER_ACCOUNT_INDEX=1\nTREND_LIGHTER_API_KEY_INDEX=2\n"
                 "TREND_LIGHTER_API_PRIVATE_KEY=x\nTREND_CONFIRM_DEDICATED=NO\n")
    try:
        LighterExchange()
        check("REAL refuses without CONFIRM_DEDICATED=YES", False)
    except RuntimeError as e:
        check("REAL refuses without CONFIRM_DEDICATED=YES", "CONFIRM_DEDICATED" in str(e))
finally:
    CFG.ENV_FILE = _orig_env

print(f"\n===== RESULT: {PASS} passed, {FAIL} failed =====")
sys.exit(1 if FAIL else 0)
