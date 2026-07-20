"""kidze-trend live test battery. Run: python tests/test_all.py
1. SIGNAL PARITY vs backtest (100 random days, exact match required)
2. LIVE-API PARITY (fresh Binance fetch vs parquet history overlap)
3. 90-DAY DRY-RUN REPLAY in a bull window (trades) + recent window (gate off -> flattens)
4. EDGE CASES: idempotency, stale data, NaN, crazy price, collision guard, tiny-delta skip
5. MIN-DEPOSIT STUDY (empirical, from ensemble weights over ~900 days)
"""
import sys
import numpy as np
import pandas as pd

sys.path.insert(0, r"C:\kidze-trend\live")
sys.path.insert(0, r"C:\kidze-trend\scripts")
import config as CFG                      # noqa: E402
import signals as SIG                     # noqa: E402
import engine as ENG                      # noqa: E402
from engine import AbortRun               # noqa: E402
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
    api, last = SIG.fetch_daily_closes(days=120)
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

# ---------- 3. 90-DAY DRY-RUN REPLAYS ----------
print("== 3. dry-run replays ==")


def replay(start, ndays, label):
    state = {"equity_usd": CFG.DEFAULT_EQUITY_USD}
    i0 = daily.index.get_loc(pd.Timestamp(start, tz="UTC"))
    n_orders = tot_turn = 0
    for i in range(i0, min(i0 + ndays, len(daily))):
        window = daily.iloc[: i + 1]
        res = ENG.run_once(dry_run=True, closes_override=window, state_override=state)
        if res["status"] == "ok":
            n_orders += len(res["orders"])
            tot_turn += sum(abs(o["delta_usd"]) for o in res["orders"])
    gross = sum(abs(v) for v in state.get("positions_usd", {}).values())
    return state, n_orders, tot_turn, gross


st_bull, n_ord, turn, gross = replay("2024-03-01", 90, "bull")
check("bull-window replay trades", n_ord > 50, f"({n_ord} orders, turnover ${turn:,.0f})")
check("bull-window gross sane", gross <= CFG.MAX_GROSS * CFG.DEFAULT_EQUITY_USD * 1.01,
      f"(final gross ${gross:,.0f})")
avg_daily_turn = turn / 90 / CFG.DEFAULT_EQUITY_USD
print(f"   bull avg daily turnover: {avg_daily_turn:.1%} of equity")

st_bear, n_ord2, turn2, gross2 = replay(str(daily.index[-70].date()), 60, "recent")
check("recent (gate-off) replay flattens", gross2 < 1.0, f"(final gross ${gross2:,.2f})")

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
                 state_override={"equity_usd": 5000.0, "positions_usd": {"LUNAUSDT": 500.0}})
    check("collision guard (foreign position -> abort)", False)
except AbortRun as e:
    check("collision guard (foreign position -> abort)", "COLLISION" in str(e))

state = {"equity_usd": 5000.0}
w2 = daily.iloc[:900]  # a bull-era day
res = ENG.run_once(dry_run=True, closes_override=w2, state_override=state)
if res["status"] == "ok" and res["orders"]:
    # rerun next day with nearly-identical positions -> most deltas should be skipped as tiny
    res2 = ENG.run_once(dry_run=True, closes_override=daily.iloc[:901], state_override=state)
    small_ok = all(abs(o["delta_usd"]) >= max(CFG.MIN_ORDER_USD, CFG.REBAL_TOL_FRAC * 5000) - 1e-6
                   for o in res2.get("orders", []))
    check("tiny-delta skip respects min order/tolerance", small_ok,
          f"({len(res2.get('orders', []))} orders day2, {len(res2.get('skipped', []))} skipped)")
else:
    check("tiny-delta scenario ran", res["status"] == "ok")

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

print(f"\n===== RESULT: {PASS} passed, {FAIL} failed =====")
sys.exit(1 if FAIL else 0)
