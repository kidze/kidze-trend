# kidze-trend v4 — SPEC: 10-random-start consistency test (v22-style), no holdout

Owner directive (2026-07-20): 10 random start dates in [now−2400d, now−365d] (seeded, reproducible),
trade each start → now, per cell. No holdout. Deliver a top-10/20 single-line spec list ranked by
CONSISTENCY (all starts positive, low maxDD ≤35% focus, Calmar) per the metric doctrine.

- Cells: the v3 granular grid (L 14-90 ×9, n 2-6 ×5, SMA 50-200 ×7 = 315), hard gate @ MM≥1.0,
  daily rebalance, 12 majors point-in-time, funding, 20bps RT, no leverage. v3 audit fixes retained
  (ffilled closes, no tomorrow-peek; SMA needs full min_periods).
- A cell's return series is start-independent (fixed rule) → each start = a compounding slice.
- Per cell × start: CAGR, Sharpe, maxDD, Calmar. Aggregate per cell: floor/median CAGR, worst DD,
  median Calmar/Sharpe, #starts positive.
- Ranking for the top list: require worst-DD ≥ −35% (G1 across ALL starts) & 10/10 positive;
  sort by floor-CAGR (the v22 "floor" idea), tiebreak median Calmar. 1-day-lag stress on the top 20.
- Caveat recorded: overlapping starts share the tail → sensitivity perturbations, not independent
  samples (kidze-td v22 doctrine).
