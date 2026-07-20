# kidze-trend LIVE — Architecture (built + tested 2026-07-20; NOT deployed)

**Strategy:** top-20 warrior ensemble (equal-weight average of 20 fixed (L,n,SMA) cells, each with
its own hard BTC>SMA gate), 12 majors, dollar-neutral, daily rebalance after 00:00 UTC close.
**Isolation:** completely independent of kidze-td — own repo, own state (`live/state/`), own logs,
own env (`live/.env`, `TREND_*` vars), own DEDICATED Lighter subaccount (to be created on deploy day).

## Components
- `config.py` — universe, TOP20 cells, tolerances, guards. `DRY_RUN=True` default.
- `signals.py` — Binance daily-close fetch (CLOSED candles only) + exact backtest-parity math
  (proven: 100 random days, zero diff vs `validate_v3` reference).
- `engine.py` — one cycle/day: fetch → sanity guards → targets → positions → deltas → orders →
  atomic state + digest log. Idempotent (same-day rerun = no-op). Self-healing (deltas always
  computed from exchange positions, so a crash mid-orders completes next run).
- `exchange.py` — `DryRunExchange` (fully functional, used by tests/paper) and `LighterExchange`
  (deploy-day skeleton: refuses to start without TREND_* keys + `TREND_CONFIRM_DEDICATED=YES` +
  lighter SDK; wiring = get_equity/get_positions/order_delta via SDK).
- `tests/test_all.py` — the 12-test battery (run before any deploy; all PASS 2026-07-20).

## Safety guards (active)
1. CLOSED-candle-only fetch; abort if latest candle ≠ expected date.
2. Raw-last-row completeness (NaN = stale data → abort; ffill can't mask it).
3. Implausible-move guard (>60%/day; calibrated: NEAR really did +38.8% on 2024-03-05).
4. Gross ≤1.05, single weight ≤30%, universe-only targets.
5. **COLLISION GUARD:** any position in the subaccount outside the 12-coin universe → hard abort
   (protects against pointing at a kidze-td subaccount).
6. Tolerance band: skip deltas < max($10, 0.4% of equity) — min-order safe by construction.

## Test results (2026-07-20) — 12/12 PASS
Signal parity (100 days, exact) · live-API parity (0 diff on closed candles) · bull replay (90d,
668 orders, ~22.5%/day turnover — matches the cost the backtest charges) · gate-off replay flattens
to $0 · idempotency · crazy-price abort · NaN abort · collision abort · tiny-delta skip ·
min-deposit study. Live check today: cells_on = 0/20 → book flat (bear regime) — correct.

## Minimum deposit (empirical, from actual ensemble weights over ~900 days)
- Median position weight 5.25% of equity; typical daily delta 2.5%; median gross 0.77.
- Smallest position weight ever seen: 0.08% → making EVERY sliver ≥$10 would need $12,000; the
  tolerance band instead skips sub-0.4% slivers (negligible tracking error).
- **Hard floor ≈ $2,500** (all material positions/deltas ≥ $10). **Recommended $5,000–$12,000.**
  Ceiling ~$15k today (Lighter thin-alt-book capacity — see docs/LIVE_ELIGIBILITY.md F1).

## Deploy-day checklist (when owner greenlights, likely at next bull regime)
1. Create DEDICATED Lighter subaccount; fund ($5k–12k); issue API key.
2. Write `live/.env`: TREND_LIGHTER_KEY / TREND_LIGHTER_SECRET / TREND_SUBACCOUNT_INDEX /
   TREND_CONFIRM_DEDICATED=YES.
3. Install `lighter` SDK for Py3.14; wire the 3 LighterExchange methods; per-market size_decimals.
4. Re-run `tests/test_all.py` (must be 12/12) + a 3-5 day DRY_RUN shadow (engine live, no orders).
5. Depth-check the 8 thin alt legs at intended size (LIVE_ELIGIBILITY F1).
6. Schedule daily run 00:00:30 UTC (07:00:30 Thailand) via Task Scheduler/NSSM (not installed yet).
7. Capstone parity: first 2 weeks live vs backtest same-days; funding-parity monitor.
