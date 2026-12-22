# kidze-trend LIVE — Architecture & Runbook (shadow deployed 2026-08-21)

> **Retired on 22 December 2026.** The scheduled job and the dashboard service described here have been removed; this
> runbook is kept as a record.

**Strategy:** top-20 warrior ensemble (equal-weight average of 20 fixed (L,n,SMA) cells, each with
its own hard BTC>SMA gate), 12 majors, dollar-neutral, daily rebalance after 00:00 UTC close.
**Isolation:** completely independent of kidze-td — own repo, own state (`live/state/`), own logs,
own env (`live/.env`, `TREND_*` vars), own DEDICATED Lighter subaccount, own dashboard port.

**Current phase: PAPER SHADOW** (`TREND_MODE=PAPER`, $5,000 paper seed, greenlit 2026-08-21).
Exit criteria (owner): 1–2 round-trip trades closed cleanly, or a few days to a week of clean runs.
REAL money requires the owner's explicit GO + the go-live checklist below.

## Components
- `config.py` — universe, TOP20 cells, tolerances, guards. Mode comes from `live/.env`
  (`TREND_MODE=PAPER|REAL`, default PAPER). The engine reads ONLY `live/.env`, never OS env vars.
- `signals.py` — Binance daily-close fetch (CLOSED candles only) + exact backtest-parity math
  (proven: 100 random days, zero diff vs `validate_v3` reference) + `gate_detail` (per-window
  Mayer readings for state/dashboard).
- `engine.py` — one cycle/day: fetch (with retry) → sanity guards → targets → MTM → positions →
  deltas → orders → atomic state + ledger + health + digest log. Idempotent (same-day rerun =
  no-op). Self-healing (deltas always computed from exchange positions). Every attempt ends with
  `state/health.json` (ok/noop/abort/error) — the dashboard alarms on bad or stale (>26h) health.
- `exchange.py` —
  - `PaperExchange`: a real simulated book — positions in coin qty at avg entry, fills at the
    engine's reference closes with 10bps/side charged (backtest parity), daily mark-to-market,
    realized/unrealized P&L. **Paper P&L = price + costs; NO funding accrual** (funding parity is
    a capstone-phase monitor). Test/replay runs (`state_override`) never touch the real ledger.
  - `LighterExchange`: WIRED real adapter (async `lighter` SDK on a background loop; API patterns
    cross-checked against kidze-td's battle-tested adapter, zero shared code). Market metadata via
    `order_book_details` (cached 20s — one fetch serves all 12 symbols); equity/positions via
    `AccountApi.account` (fail-loud, never coerced to $0); market orders via
    `SignerClient.create_market_order` with a 1% price band and venue-body error check
    (`resp.code != 200` counts as an error, not success). Positions in unknown market_ids surface
    as `UNKNOWN:<id>` so the collision guard aborts. NOT yet exercised against the venue — needs
    keys; see go-live checklist.
- `ledger.py` — append-only JSONL: `state/fills.jsonl` (every fill/attempt, mode-tagged) and
  `state/equity.jsonl` (daily snapshot). fsync per line; torn final lines tolerated on read.
- `dashboard.py` — **own service, port 8788** (kidze-td owns 8787). Stdlib HTTP, 127.0.0.1 only,
  read-only over state/ledger/log (it can never affect the book). Equity curve + gate table +
  positions + fills + health, auto-refresh 60s. NSSM service `kidze-trend-dashboard`.
- `verify_connection.py` — deploy-day READ-ONLY venue check (equity, positions, 12/12 market
  metadata, collision pre-check). Requires only `TREND_LIGHTER_ACCOUNT_INDEX`.
- `tests/test_all.py` — 36-check battery (parity, replays, edge cases, paper accounting, ledger,
  gate detail, mode guards). All PASS 2026-08-21. Run before any config/code change ships.
- `ops/kidze-trend-engine.task.xml` — the registered Task Scheduler definition.

## Scheduling (installed 2026-08-21)
- Task `kidze-trend-engine` (S4U, hidden): daily **07:05 ICT** (= 00:05 UTC, just after the close)
  + **13:05 ICT catch-up** trigger (engine no-ops if the morning run succeeded);
  StartWhenAvailable self-heals reboots. Fetch retries ride out candle-publication races.
- Service `kidze-trend-dashboard` (NSSM, auto-start): http://127.0.0.1:8788.

## Safety guards (active in every mode)
1. CLOSED-candle-only fetch; abort if latest candle ≠ expected date (after bounded waiting).
2. Raw-last-row completeness (NaN = stale data → abort; ffill can't mask it).
3. Implausible-move guard (>60%/day; calibrated: NEAR really did +38.8% on 2024-03-05).
4. Gross ≤1.05, single weight ≤30%, universe-only targets.
5. **COLLISION GUARD:** any position in the subaccount outside the 12-coin universe → hard abort.
6. Tolerance band: skip deltas < max($10, 0.4% of equity).
7. REAL mode refuses without keys + `TREND_CONFIRM_DEDICATED=YES`; `verify_connection.py` exists
   so the first venue touch is read-only.

## Minimum deposit (re-confirmed on 2026-08 data)
- Median position weight ~5.1%; typical daily |weight-delta| ~2.2%; median gross 0.75.
- **Hard floor ≈ $2,500** (all material positions/deltas ≥ $10). **Recommended $5,000–$12,000.**
  Ceiling ~$15k (Lighter thin-alt-book capacity, LIVE_ELIGIBILITY F1 — re-depth-check at deploy).

## Go-live checklist (owner GO required; do IN ORDER)
1. Owner: shadow phase exit criteria met (see top) AND fresh depth-check of the 8 thin alt legs
   at intended size (F1: DOT/DOGE/LINK/AVAX/LTC/ADA/XRP/NEAR 24h vol was $44k–$767k on 2026-07-20
   — re-observe before funding).
2. Owner: fund the DEDICATED subaccount ($5k–12k), issue API key, paste the 3 values into
   `live/.env` (template comments in the file; NEVER paste keys into a chat).
3. `python live/verify_connection.py` — read-only: equity, positions(=none expected), 12/12
   markets, collision pre-check. Must print ALL READS OK.
4. Re-run `python live/tests/test_all.py` — must be all-PASS.
5. Set `TREND_CONFIRM_DEDICATED=YES`, then `TREND_MODE=REAL` in `live/.env`. Next scheduled run
   trades real. (Paper state stays untouched — REAL reads positions from the venue, and the
   ledger tags every record with its mode.)
6. Capstone (first 2 weeks live): compare live fills vs backtest same-days; build the
   funding-parity monitor (Binance 8h in the sim vs Lighter hourly P2P live) before scaling.

## History
- 2026-07-20: engine built + 12-test battery PASS; NOT deployed (bear regime, MM 0.886).
- 2026-08-21: owner greenlit ("bull run is here"). v5 fresh-data revalidation PASS (incl. FULL
  funding history — see v5/SPEC.md for the fundingRate/startTime=0 data bug found & fixed).
  LighterExchange wired; paper book + ledger + health + dashboard + scheduler built; battery
  extended to 36 checks, all PASS. First shadow cycle 2026-08-20T17:45Z: 5/20 cells (partial
  gate — SMA50/75 on via the 08-18 reference close), 10 positions, 25% gross, equity $4,998.75
  after costs. BTC crossed above SMA200 on the 08-19 close → the 08-21 cycle runs 20/20 cells.
