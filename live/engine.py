"""kidze-trend live engine — one run per UTC day, after the 00:00 UTC daily close.

Flow: fetch closed daily candles -> sanity guards -> ensemble targets (signals.py, backtest-parity)
-> read positions -> anti-collision check -> deltas -> tolerance/min-order filter -> orders ->
atomic state save + digest log. Idempotent (same-day rerun = no-op). Self-healing: deltas are always
computed from EXCHANGE positions, never from remembered intentions, so a crash mid-orders just
completes on the next run.
"""
import datetime as dt
import json
import os
import sys

sys.path.insert(0, r"C:\kidze-trend\live")
import config as CFG                    # noqa: E402
import signals as SIG                   # noqa: E402
from exchange import DryRunExchange, LighterExchange, load_state, save_state  # noqa: E402


class AbortRun(Exception):
    pass


def log_line(msg):
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}Z] {msg}"
    print(line, flush=True)
    with open(os.path.join(CFG.LOG_DIR, "engine.log"), "a", encoding="utf-8") as f:
        f.write(line + "\n")


def sanity_check_data(closes, expected_date):
    last = closes.index[-1]
    if expected_date is not None and last != expected_date:
        raise AbortRun(f"data last date {last.date()} != expected {expected_date.date()}")
    # RAW last row must be complete for every universe symbol (ffill would mask stale/missing data)
    raw_last = closes.iloc[-1]
    if raw_last.isna().any():
        raise AbortRun(f"missing RAW closes on final row for {list(raw_last[raw_last.isna()].index)}")
    tail = closes.ffill().iloc[-2:]
    move = (tail.iloc[-1] / tail.iloc[-2] - 1).abs()
    if (move > CFG.MAX_DAILY_MOVE).any():
        bad = {s: round(float(move[s]), 3) for s in move.index if move[s] > CFG.MAX_DAILY_MOVE}
        raise AbortRun(f"implausible daily move (bad data?): {bad}")


def sanity_check_targets(tgt):
    gross = sum(abs(v) for v in tgt.values())
    if gross > CFG.MAX_GROSS:
        raise AbortRun(f"gross {gross:.3f} > MAX_GROSS {CFG.MAX_GROSS}")
    for s, v in tgt.items():
        if abs(v) > CFG.MAX_SINGLE_W:
            raise AbortRun(f"single weight |{s}|={v:.3f} > {CFG.MAX_SINGLE_W}")
        if s not in CFG.UNIVERSE:
            raise AbortRun(f"target for non-universe symbol {s}")


def run_once(dry_run=None, closes_override=None, asof=None, state_override=None):
    """One engine cycle. closes_override/asof/state_override are for tests/replay."""
    dry_run = CFG.DRY_RUN if dry_run is None else dry_run
    state = state_override if state_override is not None else load_state()
    ex = DryRunExchange(state) if dry_run else LighterExchange(state)

    if closes_override is not None:
        closes = closes_override
        expected = closes.index[-1] if asof is None else asof
    else:
        closes, last = SIG.fetch_daily_closes()
        expected = (pd_now_utc_midnight() - dt.timedelta(days=1))
        if last != expected:  # accept if API already has expected day
            raise AbortRun(f"latest closed candle {last.date()} != expected {expected.date()}")

    sanity_check_data(closes, expected)
    run_date = str(closes.index[-1].date())
    if state.get("last_run_date") == run_date:
        log_line(f"no-op: already ran for {run_date}")
        return {"status": "noop", "date": run_date}

    tgt, diag = SIG.ensemble_targets(closes, asof=None)
    sanity_check_targets(tgt)

    equity = ex.get_equity_usd()
    cur = ex.get_positions_usd()
    unknown = [s for s in cur if s not in CFG.UNIVERSE]
    if unknown:
        raise AbortRun(f"COLLISION GUARD: subaccount holds non-universe positions {unknown} — "
                       "is this really the dedicated kidze-trend subaccount? ABORTING.")

    ref_px = closes.ffill().iloc[-1]
    orders, skipped = [], []
    threshold = max(CFG.MIN_ORDER_USD, CFG.REBAL_TOL_FRAC * equity)
    for s in sorted(set(list(tgt) + list(cur))):
        want = tgt.get(s, 0.0) * equity
        have = cur.get(s, 0.0)
        delta = want - have
        if abs(delta) < threshold:
            if abs(delta) > 0.01:
                skipped.append((s, round(delta, 2)))
            continue
        orders.append(ex.order_delta_usd(s, delta, float(ref_px[s])))

    state.update({"last_run_date": run_date, "equity_usd": equity,
                  "last_diag": diag, "last_orders": orders})
    if state_override is None:
        save_state(state)
    log_line(f"{run_date} | gate cells_on={diag['cells_on']}/{diag['cells_total']} "
             f"gross={diag['gross']} positions={diag['n_positions']} "
             f"orders={len(orders)} skipped={len(skipped)} equity=${equity:,.0f}")
    return {"status": "ok", "date": run_date, "diag": diag, "orders": orders,
            "skipped": skipped, "targets": tgt}


def pd_now_utc_midnight():
    import pandas as pd
    return pd.Timestamp.now(tz="UTC").normalize()


if __name__ == "__main__":
    try:
        res = run_once()
        print(json.dumps({k: v for k, v in res.items() if k != "targets"}, default=str, indent=1))
    except AbortRun as e:
        log_line(f"ABORT: {e}")
        raise SystemExit(2)
