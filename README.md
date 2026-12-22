# kidze-trend — Regime-Gated Cross-Sectional Momentum (crypto perps)

> **Status: retired on 22 December 2026. It was only ever traded on paper, never with real money.**
>
> The paper book ran from 19 August to 21 December 2026. $5,000 of play money became $4,730.96 (-5.4%; deepest
> drawdown -10.0%). It held positions on 86 of its 125 days and stayed in cash from 13 November on, because Bitcoin was
> below every moving average the strategy watches. The backtest shows about 20% a year over five years, most of it
> earned in 2023 and 2024 (`v5/reports/summary.md`). We decided in October 2026 that this was not worth trading with
> real money.
>
> The daily job and the dashboard are removed. The price and funding data is not in this repository;
> `scripts/download_wide.py` and `scripts/update_data.py` fetch it from Binance's free public API. The code expects to
> live in `C:\kidze-trend`.

Everything below is the working documentation as it stood in August 2026, kept as a record. The best starting points are
`live/docs/ARCHITECTURE.md` and the latest `v<N>/reports/`. One lesson worth keeping: v1-v4 charged funding on only the
last ~5.5 months without anyone noticing, because Binance's fundingRate endpoint ignores `startTime=0`. That was fixed in
`scripts/update_data.py`, and v5 repeats the test with the full funding history.

---

## 1. What this strategy is (plain terms)

Each day, rank the 12 liquid crypto perps by their trailing L-day return. Go **long the top n
(winners), short the bottom n (losers), equal-weight, dollar-neutral** (gross 1.0×, net 0, NO
leverage) — i.e. **harvest the momentum spread between strong and weak coins**, not a directional
bet. Crucially, only trade **when BTC is above its ~200-day SMA** (hard on/off regime gate at
Mayer Multiple = price/SMA ≥ 1.0); otherwise sit flat. Costs: 20bps round-trip (10bps/side) on all
turnover + perp funding folded in.

**Theory:** cross-sectional momentum is the most robust documented crypto anomaly (underreaction +
performance-chasing flows), BUT it crashes in bear/chop regimes (losers snap back violently,
dispersion evaporates — Daniel-Moskowitz "momentum crashes"). The BTC>SMA200 gate keeps the
strategy only in momentum-friendly regimes. Empirically the gate IS the edge: ungated held-out
Sharpe ≈ 0.08 (coin flip); gated ≈ 0.8+.

## 2. How this was found (context)

Product of a 7-strategy standalone search (2026-07-18/19) after a wide market-research sweep
(`C:\research\crypto-shortterm-strategy-shortlist-2026-07-18.md`). Six siblings were built and
KILLED with pre-registered honesty tests: kidze-fade (funding contrarian), kidze-flow (order-flow),
kidze-revert (short-term reversion), kidze-mom (ungated momentum), kidze-pairs (cointegration),
kidze-carry (funding carry). Repeated findings: liquid majors TREND (don't revert); every "edge"
must be checked for (a) hidden beta, (b) selection bias, (c) cost survival. The owner's insight —
"momentum's regime-dependence follows the BTC cycle; hard-code that" — is what turned the killed
kidze-mom into this validated strategy. Owner rules: firehose microstructure PERMANENTLY rejected;
kidze-td & kidze-quant are hands-off; strategies must be backtestable NOW on free data.

## 3. Findings so far (chronological)

| Version | What it established |
|---|---|
| v1 verify | Edge exists; market-neutral (beta −0.02, corr −0.05); robust across params; +69% held-out (BUT that number was inflated by 3× vol-target leverage + no funding + cheap costs) |
| v1 validation | Honest conditions (funding, 20bps RT, no leverage, WF param selection): held-out Sharpe **0.89**, CAGR +14.6%, DD −23% on 12 majors. **Wider 24-asset universe HURT** (Sharpe 0.25) → keep 12 majors |
| v2 (1800d, 7 gate arms, 2240 cells) | **Hard on/off gate WINS** (median held-out Sharpe 0.79). Trading-in-bear at reduced size = monotonically worse. Continuous Mayer-Multiple ≈ soft, not better; froth-trim (MM>2.4) never triggered. **Daily rebalance > weekly.** No-gate = 0.08 (gate is the edge). **WF-selecting over 1000s of cells overfits** (0.23) → fix a robust config. 99% of 2240 cells positive |
| v4 (10 random starts 2400-720d ago, ≥2yr each, no holdout) | **91% of 315 cells positive on ALL 10 starts**; 224 cells pass 10/10-positive + worst-DD≤35%. Top-20 floor CAGRs 19-27%/yr (worst start still ≥+19%/yr). Elite all-rounder **(60/3/200): floor 23%, worst-DD −22%, median Calmar 1.79, lag-robust**. Caveat: overlapping starts = sensitivity perturbations, not independent samples. `v4/reports/` |
| v3 (granular 315-cell grid, audit fixes) | **100% of cells Sharpe>0**, 84% pass G1 (DD≤35%). Audit: fixed a minor tomorrow-peek in eligibility; added 1d embargo; close-to-close convention bounded by a 1-day-lag stress. **Improved WF (Calmar-ranked + DD-gated): Sharpe 1.44 / Calmar 1.39; top-10 ensemble ≈ same.** KEY: rank-persistence ≈ zero WITHIN the grid (top decile +1.21 vs bottom +1.15 fwd Sharpe) → cells are one strategy + noise; don't chase the best cell — deploy a robust central cell or ensemble. **Lag stress: fast cells (L=14) lose ~45% of total under 1-day execution lag; slow cells (L=60-90) barely degrade → prefer L≥60 for deployability.** Warriors in `v3/reports/summary.md` |

## 4. Repo layout

```
data/raw/            {SYM}_1h.parquet (Binance perp 1h klines), {SYM}_funding.parquet (8h funding)
scripts/download_wide.py     data downloader (REST, auto-listing detection)
scripts/update_data.py       refresh the deployed 12-major universe + FULL funding history
scripts/backtest_trend.py    v1 exploration (momentum + trend-following + gates)
scripts/verify_xs_bull.py    v1 verification battery (costs/robustness/beta)
scripts/validate.py          v1 honest validation (WF param selection, funding, 20bps)
scripts/compare_uni.py       12 vs 24 universe comparison
scripts/validate_v2.py       v2: 1800d, 2240 cells, 7 gate arms
scripts/validate_v3.py       v3: granular grid + audit fixes + improved WF mechanics
scripts/validate_v5.py       v5: fresh-data revalidation (v3 methodology + TOP20 ensemble view)
v1/ .. v5/           per-version SPEC.md + reports/
live/                the deployed engine — README there: docs/ARCHITECTURE.md (paper book, ledger,
                     Lighter adapter, dashboard :8788, scheduler, deploy-day + go-live checklists)
```

## 5. Doctrine / conventions (owner-set)

- **REAL MONEY only on the owner's explicit GO** (2026-08-21: paper shadow approved and running;
  the flip to REAL = `TREND_MODE=REAL` in `live/.env` + keys + `TREND_CONFIRM_DEDICATED=YES`).
- Costs: **20bps round-trip (10bps/side)** flat, on turnover. Funding always folded into perp sims.
- **No leverage** in headline results (gross 1.0). Universe = **12 majors** (BTC ETH SOL XRP DOGE ADA
  BNB AVAX LINK LTC DOT NEAR), point-in-time ≥180d history. Daily rebalance. Hard gate @ MM 1.0.
- Metrics priority (owner doctrine): compound/CAGR (KING) > Calmar > maxDD (focus ≤35%) > Sharpe;
  PSR (never DSR). Judge on held-out / walk-forward, never on full-period alone.
- Honesty tests every version: held-out OOS, cost stress, beta/market-neutrality check, grid-breadth
  (robust neighborhood, not best cell), no selecting on the OOS window.
- Interpreter: `%LOCALAPPDATA%\Programs\Python\Python314\python.exe` (pandas 3), never bare `python`.

## 6. Known caveats (standing)

- Crypto XS momentum is a KNOWN factor → crowding/decay risk. ~5yr usable perp history, one era.
- Universe = today's liquid majors → mild survivorship (no LUNA/FTT; all 12 were already major by
  2020, so modest, but real — flagged, unfixed).
- Gate relies on BTC>SMA200 continuing to mark momentum-friendly regimes. MM ≈ 0.886 on 2026-07-18
  (flat all of the frozen month, −0.57%); BTC crossed BACK ABOVE SMA200 on the 2026-08-19 close
  (MM 1.0045) — margin thin, whipsaw around ~$69k possible; the engine handles on/off automatically.
- Paper-book P&L = price + 10bps/side costs, NO funding accrual (live funding parity is a
  capstone-phase monitor, per `live/docs/ARCHITECTURE.md`).
- Close-to-close execution convention (trade at the same daily close that forms the signal);
  v3 adds a 1-day-lag stress to quantify this.
