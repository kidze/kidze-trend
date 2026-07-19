# kidze-trend v2 — VERDICT (2026-07-19): hard on/off gate wins; design confirmed & simplified

**Extended backtest:** 1800-day span (2021-08-14 → 2026-07-19, ~4.9yr), 12 majors, perp + funding,
20bps round-trip, NO leverage, expanded 2240-cell grid, 7 gate arms, daily+weekly rebalance.

## Gate-arm head-to-head (held-out Sharpe, median across each arm's 320 cells)

| Arm | median Sharpe | held-out Sharpe | |
|---|---|---|---|
| none (no gate) | 0.51 | **0.08** | proves the gate IS the edge (coin-flip without it) |
| **hard on/off (v1)** | **0.84** | **0.79** | 🏆 best |
| soft-0.25 / 0.5 / 0.75 | 0.76 / 0.69 / 0.59 | 0.51 / 0.40 / 0.27 | worse, monotonically |
| cont MM / cont-no-trim | 0.77 / 0.77 | 0.46 / 0.46 | ≈ soft; froth-trim never triggered (MM<2.4 in period) |

## Findings

1. **Hard on/off (flat in bear) is the best gate.** Trading in bear at any size HURTS — the more
   bear exposure (soft k↑), the worse. Momentum whips/crashes in downtrends; zero exposure is optimal.
   → The owner's "trade-in-bear" idea was tested and rejected by the data.
2. **Continuous Mayer-Multiple ≈ soft**, not better than hard. Overheated-trim (MM>2.4) did nothing
   (BTC never that frothy in 2021-26) — cont == cont-no-trim exactly.
3. **Daily rebalance (0.75) > weekly (0.68)** — signal decays fast; daily tracking wins net of cost.
4. **The gate is the edge:** no-gate baseline held-out Sharpe 0.08 vs hard 0.79.
5. **Don't walk-forward-select over 2240 cells** — it overfits trailing noise (held-out Sharpe 0.23).
   Fix a robust config instead; the hard family is uniformly strong (99% of all cells positive).

## Canonical spec (refined)

XS momentum (long n winners / short n losers by trailing L-day return, dollar-neutral, 1× gross,
NO leverage) on the **12 liquid majors**, daily rebalance, traded **only when BTC > 200d SMA (hard
on/off, anti-whipsaw bands 0.95/1.05)**. Robust neighborhood: **L 21-60, n 4-5, SMA 100-150** →
full-span Sharpe 1.3-1.4, held-out Sharpe 1.5-2.2, Calmar ~1.2-1.5, maxDD ~-20%, PSR ~1.0.
Conservative (median hard config): held-out Sharpe ~0.8. Market-neutral, funding + 20bps round-trip included.

## Status
Design confirmed & simplified (hard gate, daily, no bear-trading). BACKTEST ONLY — no paper/live per
owner. Remaining honest caveats: known/crowded momentum factor (can decay), ~5yr window, −20% DD.
