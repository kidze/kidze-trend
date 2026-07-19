# kidze-trend v1 — VALIDATION RESULT (2026-07-19)

**Proper walk-forward validation of the winner: XS momentum × BTC>SMA200 bull gate.**
Conditions: funding INCLUDED, flat **20bps round-trip (10bps/side)**, **NO leverage** (unlevered
dollar-neutral book), **walk-forward monthly parameter selection** (best trailing-2yr Sharpe → trade
forward; no look-ahead in config choice). Backtest only — NO paper/live.

## Result — VALIDATED (on the 12 liquid majors)

| Metric (12-major) | Value |
|---|---|
| WF-deployable, full 4yr (2022-07→2026) | CAGR +12.0%, Sharpe 0.69, maxDD −23% |
| WF-deployable, **held-out 2yr (2024-07→2026)** | **CAGR +14.6%, Sharpe 0.89** |
| Config-grid breadth (36 configs) | **97% positive**, median Sharpe 0.70, best-fixed Sharpe 1.12 (CAGR +23%) |

The edge SURVIVES full honest conditions: real, market-neutral, cost-surviving at 20bps round-trip,
funding-inclusive, robust across the config neighborhood (97% positive), and **deployable via
walk-forward selection** (held-out WF Sharpe 0.89 ≈ best-fixed 1.12 → configs pickable from history).

## Two findings from the validation

1. **Keep the universe to the 12 liquid majors.** Widening to 24 (adding smaller/newer alts) HURT
   badly: WF held-out Sharpe fell 0.89 → 0.25. Momentum is cleaner on liquid, long-history majors.
2. **The earlier +69% / Sharpe 1.3 was inflated** by 3× vol-target leverage + no funding + cheaper
   tiered costs + an in-sample-friendly single config. Honest unlevered quality = **Sharpe ~0.8,
   CAGR ~12-15%, maxDD −23%.** (Vol-targeting scales CAGR/DD together; Sharpe unchanged.)

## Honest caveats (real, not fatal)

- Sharpe ~0.8 solid but not spectacular; −23% max DD is meaningful (Calmar ~0.5-0.6).
- Crypto momentum is a KNOWN, crowded factor → can decay; not a secret edge.
- ~4yr data, ONE ~2yr held-out; leans on BTC>SMA200 continuing to mark momentum-friendly regimes.
- Multiplicity: found in a large search; the 97%-config breadth + working WF-selection are the defense.

## Status / canonical spec

**VALIDATED as a real, deployable market-neutral edge (12 majors).** Per owner: backtest only, no
paper/live yet. Spec = XS momentum (long n winners / short n losers by trailing 14-60d return,
dollar-neutral) on the 12 liquid perps, traded ONLY when BTC > 200d SMA, daily rebalance,
walk-forward-selected (L, n, SMA) params. Wider universe rejected.
