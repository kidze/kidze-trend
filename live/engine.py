"""kidze-trend live engine — one run per UTC day, after the 00:00 UTC daily close.

Flow: fetch closed daily candles (with retry) -> sanity guards -> ensemble targets (signals.py,
backtest-parity) -> mark-to-market (paper) -> read positions -> anti-collision check -> deltas ->
tolerance/min-order filter -> orders -> atomic state save + ledger + health + digest log.
Idempotent (same-day rerun = no-op). Self-healing: deltas are always computed from EXCHANGE
positions, never from remembered intentions, so a crash mid-orders just completes on the next run.
Every attempt ends with state/health.json written (ok / noop / abort / error) — the dashboard
turns red when health goes stale or bad, so a silent scheduler failure is visible within a day.
"""
import datetime as dt
import json
import os
import sys
import time
import traceback

sys.path.insert(0, r"C:\kidze-trend\live")
import config as CFG                    # noqa: E402
import ledger                           # noqa: E402
import signals as SIG                   # noqa: E402
from exchange import PaperExchange, LighterExchange, load_state, save_state  # noqa: E402


class AbortRun(Exception):
    pass


def log_line(msg):
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}Z] {msg}"
    print(line, flush=True)
    with open(os.path.join(CFG.LOG_DIR, "engine.log"), "a", encoding="utf-8") as f:
        f.write(line + "\n")


def write_health(status, message="", run_date=None):
    """status: ok | noop | abort | error. Atomic write; the dashboard's primary signal."""
    p = os.path.join(CFG.STATE_DIR, "health.json")
    tmp = p + ".tmp"
    rec = {"ts": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "status": status, "message": str(message)[:500], "run_date": run_date,
           "mode": CFG.MODE}
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=1)
    os.replace(tmp, p)


def fetch_closed_candles(expected):
    """Fetch with two retry budgets: network errors (backoff) and the candle-not-out-yet race
    right after 00:00 UTC (fixed waits). Raises AbortRun when both are exhausted."""
    net_left, wait_left = CFG.FETCH_RETRIES, CFG.CANDLE_WAIT_RETRIES
    while True:
        try:
            closes, last = SIG.fetch_daily_closes()
        except Exception as e:                             # noqa: BLE001
            net_left -= 1
            if net_left <= 0:
                raise AbortRun(f"fetch failed after {CFG.FETCH_RETRIES} tries: {e}") from e
            log_line(f"fetch error ({str(e)[:120]}); retry in 60s ({net_left} left)")
            time.sleep(60)
            continue
        if last == expected:
            return closes
        wait_left -= 1
        if wait_left <= 0:
            raise AbortRun(f"latest closed candle {last.date()} != expected {expected.date()} "
                           f"after {CFG.CANDLE_WAIT_RETRIES} waits")
        log_line(f"candle {expected.date()} not out yet (have {last.date()}); "
                 f"waiting {CFG.CANDLE_WAIT_S}s ({wait_left} left)")
        time.sleep(CFG.CANDLE_WAIT_S)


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
    """One engine cycle. closes_override/asof/state_override are for tests/replay.
    dry_run=None follows TREND_MODE; True forces the paper book; False forces REAL."""
    paper = (CFG.MODE == "PAPER") if dry_run is None else bool(dry_run)
    is_test = state_override is not None
    state = state_override if state_override is not None else load_state()
    ex = PaperExchange(state, record=not is_test) if paper else LighterExchange(state)

    if closes_override is not None:
        closes = closes_override
        expected = closes.index[-1] if asof is None else asof
    else:
        expected = pd_now_utc_midnight() - dt.timedelta(days=1)
        closes = fetch_closed_candles(expected)

    sanity_check_data(closes, expected)
    run_date = str(closes.index[-1].date())
    if state.get("last_run_date") == run_date:
        log_line(f"no-op: already ran for {run_date}")
        return {"status": "noop", "date": run_date}

    tgt, diag = SIG.ensemble_targets(closes, asof=None)
    sanity_check_targets(tgt)
    ref_px = closes.ffill().iloc[-1]

    if paper:
        ex.mark_to_market(ref_px)
    equity = ex.get_equity_usd()
    cur = ex.get_positions_usd()
    unknown = [s for s in cur if s not in CFG.UNIVERSE]
    if unknown:
        raise AbortRun(f"COLLISION GUARD: subaccount holds non-universe positions {unknown} — "
                       "is this really the dedicated kidze-trend subaccount? ABORTING.")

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

    order_errors = [o for o in orders if o.get("err")]
    for o in order_errors:
        log_line(f"ORDER ERROR {o['sym']}: {o['err']}")

    equity_after = ex.get_equity_usd()                     # paper: pre-trade minus fill costs
    turnover = sum(abs(o["delta_usd"]) for o in orders if not o.get("skipped"))
    state.update({"last_run_date": run_date, "equity_usd": round(equity_after, 2),
                  "last_diag": diag, "last_orders": orders,
                  "positions_usd": {k: round(v, 2) for k, v in ex.get_positions_usd().items()},
                  "gate_detail": SIG.gate_detail(closes),
                  "targets": {k: round(v, 5) for k, v in tgt.items()},
                  "mode": "PAPER" if paper else "REAL"})
    if paper:
        state["positions_detail"] = ex.positions_detail()
        state["cash_usd"] = round(ex.paper["cash_usd"], 2)
        state["unrealized_usd"] = round(ex.unrealized_usd(), 2)
    if not is_test:
        save_state(state)
        ledger.append_equity({
            "date": run_date, "mode": "PAPER" if paper else "REAL",
            "equity_usd": round(equity_after, 2),
            "cash_usd": round(ex.paper["cash_usd"], 2) if paper else None,
            "unrealized_usd": round(ex.unrealized_usd(), 2) if paper else None,
            "gross_usd": round(sum(abs(v) for v in ex.get_positions_usd().values()), 2),
            "cells_on": diag["cells_on"], "cells_total": diag["cells_total"],
            "n_positions": diag["n_positions"], "n_orders": len(orders),
            "n_skipped": len(skipped), "turnover_usd": round(turnover, 2),
            "n_order_errors": len(order_errors)})
    log_line(f"{run_date} | {'PAPER' if paper else 'REAL'} | "
             f"cells_on={diag['cells_on']}/{diag['cells_total']} gross={diag['gross']} "
             f"positions={diag['n_positions']} orders={len(orders)} skipped={len(skipped)} "
             f"errors={len(order_errors)} equity=${equity_after:,.2f}")
    return {"status": "ok" if not order_errors else "ok_with_errors", "date": run_date,
            "diag": diag, "orders": orders, "skipped": skipped, "targets": tgt,
            "equity_usd": equity_after}


def pd_now_utc_midnight():
    import pandas as pd
    return pd.Timestamp.now(tz="UTC").normalize()


if __name__ == "__main__":
    try:
        res = run_once()
        write_health("ok" if res["status"] != "noop" else "noop",
                     message=res.get("status", ""), run_date=res.get("date"))
        print(json.dumps({k: v for k, v in res.items() if k != "targets"},
                         default=str, indent=1))
        if res["status"] == "ok_with_errors":
            raise SystemExit(3)
    except AbortRun as e:
        log_line(f"ABORT: {e}")
        write_health("abort", message=str(e))
        raise SystemExit(2)
    except SystemExit:
        raise
    except Exception as e:                                 # noqa: BLE001
        log_line(f"ERROR: {e}\n{traceback.format_exc()}")
        write_health("error", message=repr(e))
        raise SystemExit(1)
