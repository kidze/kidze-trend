# kidze-trend — Live-Eligibility Report (2026-07-20)

**Question:** can the validated strategy (XS momentum × BTC>SMA200 gate, 12 majors, daily) run live?
**Verdict: YES — highest live-eligibility of any strategy in the stable — with 3 honest flags (below),
one of them material (Lighter alt-book liquidity).** BACKTEST-ONLY status unchanged; this is analysis.

## 1. Features: all attainable, trivially computable, free

The entire model consumes **daily closes only**: 12×(L+1) Binance perp daily closes for the ranking
+ 200 BTC daily closes for the gate. Source: free Binance REST (`/fapi/v1/klines`, no key). Compute =
one rank + one SMA: **<1 second, no ML inference, no websockets, no order book, no firehose.**
Refresh cadence: **once per day** after the 00:00 UTC daily close (= 07:00 Thailand). Use the CLOSED
candle only (classic bug source; must fetch the previous completed day).

## 2. Execution timing risk: bounded by design

Backtest convention = trade at the same close that forms the signal. Live = seconds/minutes after.
Our v3/v4 **1-day-lag stress** (trade a FULL DAY late) bounds the worst case: the recommended slow
warriors (L=60-90) keep ~75-92% of their edge even then. Live latency sits far inside that bound.

## 3. How many models per subaccount? ALL of them — netting makes it natural

This strategy is **target-weight based** (each model = a vector of desired ±weights), unlike
kidze-td (event-based trades with individual exits, where netting is a constraint). On Lighter,
positions net per market per subaccount — which here is a FEATURE: run any number of cells by
having the engine compute the **combined (e.g. averaged) target weight vector** and trade the
subaccount to it. One subaccount = one aggregate book = N models at zero extra infra.
🛑 **MUST be a NEW, dedicated subaccount** — sharing one with kidze-td's live books would net
against TD's positions and corrupt both.

## 4. Reference live architecture (~small; NOT built — report only)

Daily scheduled engine (07:00:30 Thailand):
1. Fetch daily closes (12 perps + BTC) from Binance REST; verify candle closed & data sane.
2. Compute trailing-L ranks → target weights (cell or ensemble); apply gate (BTC vs SMA); if
   gate OFF → target = all zeros (flat).
3. Read current Lighter subaccount positions → diff vs target → send delta orders (market/marketable
   on majors); verify fills; retry/alert on failure.
4. Persist state + append log; daily digest. Key-management playbook already exists (kidze-td memory).
Patterns (not code) reusable from kidze-td live: reboot recovery, funding-parity monitor, capstone
backtest-vs-live parity test. Estimated build: a few hundred lines + lighter-python SDK.

## 5. HONEST FLAGS

**F1 — MATERIAL: Lighter alt books are thin (observed 2026-07-20, 24h quote volume):**
BTC $417M · ETH $248M · SOL $20.5M · BNB $5.8M — fine.
**NEAR $767k · XRP $551k · ADA $425k · LTC $180k · AVAX $170k · LINK $163k · DOGE $70k · DOT $44k — thin.**
The backtest's 20bps cost is realistic on Binance but NOT guaranteed on Lighter's thin alt legs:
a $2k DOT position (n=3, $12k book) ≈ 4.5% of DOT's entire daily Lighter volume. **Practical capacity
today ≈ $5-15k per book** with gradual entries; beyond that, slippage will exceed the modeled cost.
Min order sizes are no issue ($10 min notional everywhere). Mitigations if deploying: small book,
spread entries, passive/limit entries on thin legs, or accept wider realized cost and monitor.

**F2 — Funding basis:** backtest charges Binance 8h funding; live pays Lighter hourly P2P funding.
Correlated but not equal; momentum longs (pumped coins) systematically pay. kidze-td live already
monitors this parity — same monitoring applies. Modest, measurable.

**F3 — The gate is OFF right now:** BTC Mayer Multiple ≈ 0.886 (2026-07-18) → strategy would deploy
FLAT and sit in cash until BTC > SMA200. Zero cashflow until the regime turns. That is the design
working, not a bug — but expectations should match.

Minor: no intraday risk management by design (daily resolution; at 1× gross, liquidation risk ≈ nil,
but intraday spikes go unmonitored between rebalances). Signal venue (Binance) ≠ execution venue
(Lighter) basis — same accepted pattern as kidze-td live. Survivorship/decay caveats stand (README).

## 6. If greenlit later (checklist, not started)
Dedicated Lighter subaccount + API key · engine build + dry-run mode · capstone parity test
(paper vs backtest on same days) · depth check at intended size on the 8 thin legs · funding-parity
monitor · daily digest → owner. Owner rule: NOTHING goes live until owner says.
