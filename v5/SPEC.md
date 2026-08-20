# kidze-trend v5 — fresh-data revalidation before shadow deploy (SPEC)

**Signed before any run: 2026-08-21 (ICT). Purpose:** the repo froze 2026-07-19/20; owner greenlit
deploy prep 2026-08-21 ("the bull run is here"). Before the paper/shadow book goes on, re-verify the
validated edge on data through the present. **No new research** — this is v3's exact methodology on
refreshed data, plus the TOP20 live-ensemble view. Nothing here re-picks cells; the deployed
ensemble stays the v4 TOP20 (config.py) regardless of v5 cell rankings (anti-argmax-chasing rule,
v3 lesson: rank persistence within the grid ≈ 0).

## Data
- Re-download 1h klines + funding for the **12 majors only** (deployed universe) from Binance FAPI,
  full history from listing through the latest closed candles, via `scripts/update_data.py`
  (reuses `download_wide.klines_1h/funding` verbatim; same parquet schema, same files in
  `data/raw/` — this also refreshes the parity reference the live test battery loads).
- Everything downstream reads the same parquets as v1–v4 (no duplicate data).
- **Funding-coverage fix (found during refresh, documented BEFORE the run):** Binance's
  `fundingRate` endpoint ignores `startTime=0` and returns only the latest 500 rows, so every
  `_funding.parquet` used by v1–v4 covered only ~5.5 months — older history was charged ZERO
  funding. `update_data.funding_full` pages from each symbol's listing timestamp; v5 therefore
  charges funding over the FULL span. Expect v5 absolute numbers ≤ v3/v4 on like-for-like cells;
  the delta is the previously-uncharged funding, not edge decay. Acceptance thresholds unchanged.

## Methodology (code-sourced: `scripts/validate_v5.py`, importing `validate_v3` — v3 file untouched)
- Panel: daily closes = 1h closes resampled 1D last; `Cff = ffill` (v3 audit semantics: carry
  through outages, no tomorrow-peek). Funding: Binance 8h rates, cumulative, **inside the sim**.
- Spans re-anchored to the new data end: `START = end − 1800d`, `SPLIT = end − 730d` (held-out).
- Grid: identical 315 cells (L ∈ {14,21,28,35,42,50,60,75,90} × n ∈ {2..6} × SMA ∈
  {50,75,100,120,150,175,200}), hard gate MM ≥ 1.0 (shift-1), daily rebalance, 20 bps RT cost
  (`COST=0.0010` per side on turnover), no leverage.
- **TOP20 live-ensemble series (primary deliverable):** mean of the 20 per-cell **net** return
  series (config.py TOP20). Note: this is *conservative* on costs vs the real aggregated book —
  the live engine trades the netted weight average, whose turnover ≤ average of per-cell turnovers.
- Segment check: cumulative TOP20 return over 2026-07-19 → data end (gate was off most of the
  stretch; expect ≈ flat, confirming the freeze period cost nothing).

## Metrics & report (`v5/reports/summary.md`, grid → `v5/reports/grid.csv`)
Full set per table: compound total (KING), CAGR, Sortino, Sharpe, maxDD, Calmar, PSR, exposure
(% days on), turnover/day — continuous view primary, per-year + held-out shown. No MDD gate on
reporting; G1 (maxDD ≤ 35%) shown as a flag column as in v3.

## Acceptance (deploy-blocking)
1. TOP20 ensemble: continuous compound positive on the full span AND held-out span; held-out
   Sharpe within family of v3/v4 results (≳ 0.7); maxDD not materially worse than −25%.
2. Grid health: % cells Sharpe>0 comparable to v3 (was 100%); no sign-flip of the strategy.
3. Freeze-period segment ≈ flat (gate did its job while we were away).
If any fail → STOP, report to owner before any shadow deploy.
