# kidze-trend v1 — VERDICT: 🟢 KEEP (first verified edge in the search)

**Date:** 2026-07-19 · Regime-gated momentum + trend-following, 4yr window, OOS = held-out last 2yr.

## Conclusion

**Cross-sectional momentum GATED by a BTC bull regime (BTC > 200-day SMA) is a real, robust,
market-neutral edge — the first strategy to survive the honest bar after six nulls.**
The owner's hypothesis (regime = BTC cycle, hard-code it) was the key that flipped momentum from
a coin-flip to a fundable strategy.

## The strategy

- Universe: 12 liquid perps. Daily. Rank by trailing-return (lookback ~30-90d); **long the n winners,
  short the n losers, dollar-neutral** (cross-sectional momentum).
- **Regime gate (the crux):** trade ONLY when BTC close > BTC 200-day SMA (causal). Flat otherwise.
- Inverse-vol / vol-target sizing. Tiered per-asset costs.

## Verification (every test that killed the prior six — this one passes)

| Test | Result |
|---|---|
| Honest OOS-selection (rank first-2yr, measure held-out 2yr) | top params → **100% positive, +51% median** |
| Cost sensitivity (held-out) | +85% @5bps, +55% @10bps, **+10% @20bps**; tiered **+69%** |
| SMA-window robustness | all of SMA 100/150/200/250/300 positive held-out (+17% to +69%) |
| Lookback × n-legs | all 12 combos (lb 14-90 × n 2-4) positive held-out (+20% to +91%) |
| Yearly stability | 2023 +66%, 2024 +58%, 2025 +11% (not one stretch); maxDD −23% |
| Market-neutral (beta) | corr to basket −0.045, beta −0.02, net-$ exposure 0.0000 |
| Gate ON fraction (held-out) | 51% — trades half the time, off in non-bull stretches |

Best cell: MOM-XS lb60 n3 bull-SMA200: full-4yr +191%, first-2yr +72%, held-out +69% (tiered),
Sharpe ~1.2-1.3, PSR 0.95-0.99. Robustness across the neighborhood is the real evidence (not one cell).

Note: the simple BULL gate (BTC>SMA200) works; a fancier efficiency-ratio "chop" gate did NOT.
Proper breakout trend-following did NOT work even gated — the edge is specifically XS-momentum × bull-regime.

## Honest caveats (verified, not yet deployable)

- Crypto momentum is a KNOWN, somewhat-crowded factor — this is not a secret edge, and it can decay.
- Limited history: ~4yr total, ONE ~2yr held-out period. Needs more out-of-sample (forward paper) confidence.
- Regime-timing dependent: relies on BTC>SMA200 continuing to mark "momentum-friendly" regimes; a
  structurally different future regime could degrade it.
- Multiplicity: found within a large multi-strategy search; the neighborhood-wide robustness is the
  defense, but a formal multiplicity-honest PSR + a fresh held-out are warranted before capital.
- ~23% drawdowns; 40% positive months (positively skewed — big winners, more small losers).

## Next (promotion path, not deployment yet)

1. Proper validation build: wider universe (more perps), expanding walk-forward with the gate,
   multiplicity-honest PSR, more held-out splits, funding-cost included, Lighter-realistic slippage.
2. Then a 1wk/1mo/3mo paper trade before any capital.
Data (1h klines) referenced from kidze-carry; engine here.
