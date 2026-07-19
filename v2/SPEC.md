# kidze-trend v2 — SPEC (for owner sign-off before running)

**Strategy (unchanged core):** cross-sectional momentum on liquid crypto — each day rank the coins by
trailing return, go **equal-weight long the top n / short the bottom n, dollar-neutral (1× gross, no
leverage)**, but only participate when a **BTC regime gate** says momentum is in a friendly regime.
Market-neutral (harvest the winner-vs-loser spread; not a directional bull/bear bet).

v2 changes vs the validated v1: (1) **extend history**, (2) **BTC-spot-extended gate**, (3) **gate
variants incl. soft scale-down + continuous Mayer Multiple**, (4) **expanded cell grid**.
BACKTEST ONLY — no paper/live.

---

## 1. Span (CONFIRMED from actual Binance listing dates, probed 2026-07-19)

Spot listings: BTC/ETH 2017-08-17, BNB 2017-11, LTC 2017-12, ADA 2018-04, XRP 2018-05, LINK 2019-01,
DOGE 2019-07, SOL 2020-08, DOT 2020-08, AVAX 2020-09, NEAR 2020-10.
Coins tradeable (≥180d hist): ≥4 → 2018-06-17 · ≥6 → 2018-11-04 · ≥8 → 2020-01 · ≥10 → 2021-02 · 12 → 2021-04.

Two backtests:
- **A) Perp (deployable):** ~2021-01 → 2026-07 (~5.5yr; full 12 from 2021-04). Perp prices + **funding**
  + 20bps round-trip. (Perps launched later than spot → can't extend before ~2020.)
- **B) Spot (robustness, more cycles):** **2018-06-17 → 2026-07 (~8yr)** — or start 2018-11 (6 coins,
  less thin). Spot prices, **no funding**, 20bps round-trip. Early years thin (4-6 coins → n≤2-3),
  solid from 2020. Tests through the 2018 bear + 2020 COVID crash. **This is "how far back we can go."**
- BTC gate history extended with **BTC spot** (2017-08+) so SMA200 is warm from day 1.

## 2. Universe (12 majors, point-in-time)

BTC ETH SOL XRP DOGE ADA BNB AVAX LINK LTC DOT NEAR. An asset is eligible on a day only once it has
**≥180 days** of history + valid prices. Early years (spot) trade fewer names (~6 in 2018), more later.
(Widening to 24 was tested in v1 and REJECTED — it hurt.)

## 3. Signal & sizing (unchanged)

- Daily: trailing **L-day return** per asset → rank → long top **n** (+0.5/n each), short bottom **n**
  (−0.5/n each). Needs ≥2n eligible names else flat that day.
- **Dollar-neutral, gross 1.0, NO leverage, NO vol-target** (baseline). Rebalanced per the cell's cadence.

## 4. Regime gate — the v2 experiment (3 modes to compare)

Gate uses the **Mayer Multiple MM = BTC_price / BTC_SMA(w)** (causal, 1-day lag). Size-multiplier by arm:

| MM zone | (a) HARD | (b) SOFT | (c) CONTINUOUS |
|---|---|---|---|
| < 0.8 deep bear | 0% | k% | ~0% |
| 0.8–0.95 bear | 0% | k% | ramp 0→~60% |
| 0.95–1.05 transition | anti-whipsaw: hold prior | hold prior | ~70-90% |
| 1.05–2.4 healthy bull | 100% | 100% | 100% |
| > 2.4 overheated | 100% | 100% | trim 100→~30% |

- **(a) HARD on/off** (=v1): full in bull, flat in bear. Anti-whipsaw bands: bull ≥1.05, bear ≤0.95, hold between.
- **(b) SOFT floor:** never fully off — **k ∈ {0.25, 0.5}** size in bear, full in bull (owner's "trade in bear" idea).
- **(c) CONTINUOUS MM:** smooth size tracking MM; ~0 in deep bear, full in the healthy 1.05-2.4 zone,
  **trims when frothy (MM>2.4)** to dodge blow-off-top reversals. Trades across bear+bull at varying size.

Current reading (2026-07-18): BTC ≈ $64,834, SMA200 ≈ $73,203 → **MM ≈ 0.886 (bear)** → today Arm a=flat,
b=~50%, c=~40%. (Whole-market regime would ideally use a total-mktcap index, but that's paywalled → BTC proxy.)

## 5. Costs & funding

- **20bps round-trip (10bps/side) flat**, on daily turnover.
- **Funding:** included in backtest A (perp era, Binance 8h rates — momentum longs pay, a real drag);
  excluded in B (spot has no funding).

## 6. Expanded cell grid (a "cell" = one fixed combo of ALL of these)

| Knob | v1 | **v2 (expanded)** |
|---|---|---|
| L (lookback, days) | 14,30,60,90 | **7, 14, 21, 30, 45, 60, 90, 120** |
| n (legs/side) | 2,3,4 | **2, 3, 4, 5** |
| SMA window (days) | 150,200,250 | **100, 150, 200, 250, 300** |
| gate mode | hard only | **hard, soft-0.25, soft-0.5, MM-continuous** |
| rebalance | daily | **daily, weekly** (weekly = lower turnover/cost — possible hidden gem) |

= 8 × 4 × 5 × 4 × 2 = **1,280 cells.** (Computed efficiently: rank-weights depend only on (L,n),
so 8×4=32 weight sets are built once, then combined cheaply with gates/SMA/rebalance.)

## 7. How results are judged (same honest bar as v1)

- **Walk-forward deployable:** each month pick the best cell by trailing-2yr Sharpe, trade it next
  month, stitch forward-only returns. (Also report **best FIXED cell** and **grid breadth** = % of
  1,280 cells positive — the robustness/anti-multiplicity evidence.)
- **Windows:** full span + held-out last 2yr (2024-07→2026).
- **Metrics:** CAGR, Sharpe, maxDD, Calmar, PSR, and market-neutrality (corr to basket, net exposure).
- Compare the 3 gate modes head-to-head (does soft/continuous beat hard on/off?).

## 8. Deliverables

`v2/reports/`: the two backtests (perp / spot), gate-mode comparison, full grid, WF-vs-fixed, per-year.

## 9. Data to download

- BTC **spot** (Binance, 2017+) → extend the SMA200 gate.
- 12-coin **spot** klines (Binance, from listing) → backtest B.
- Perp klines + funding for the 12 → already downloaded (reuse).

---

**Open for your edits:** span choices, the 3 gate modes / k values, the grid ranges, weekly-vs-daily,
or whether to run both A & B or just one. Say go (with any tweaks) and I'll download + run.
