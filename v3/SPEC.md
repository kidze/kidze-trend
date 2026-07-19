# kidze-trend v3 — SPEC (granular grid, audit fixes, improved WF mechanics)

Owner directives (2026-07-19): hard on/off gate @ MM 1.0 · granular-not-wider grid · daily rebalance ·
20bps RT kept · add maxDD(≤35%) + Calmar to model selection · audit lookahead/purge/embargo ·
deliver the "warriors" shortlist with specs. BACKTEST ONLY.

## 1. Grid (granular, 315 cells; each cell = one FIXED (L, n, SMA) strategy)

| Knob | Values |
|---|---|
| L lookback (d) | **14, 21, 28, 35, 42, 50, 60, 75, 90** (9 — fills the strong 14-90 zone) |
| n legs/side | **2, 3, 4, 5, 6** (5 — n≤6 is a hard cap: 2n ≤ 12 coins; owner asked 8, impossible) |
| SMA gate (d) | **50, 75, 100, 120, 150, 175, 200** (7 — granular inside the strong 100-150 zone, incl. owner's 120) |
| gate | LOCKED: hard on/off @ MM ≥ 1.0 (plain threshold, no bands — owner choice) |
| rebalance | LOCKED: daily |

Span: last-data − 1800d (2021-08-14 → 2026-07-19). 12 majors, funding, 20bps RT, no leverage.

## 2. Lookahead / cheating audit (owner-requested) — findings

Audited every timing path in the v1/v2 code:
1. ✅ Signal→return: weights formed at close t, earn t→t+1 (standard close-to-close). Mild optimism
   (live trades seconds after the close print) → v3 ADDS a **1-day execution-lag stress** on the
   warriors to quantify it.
2. ✅ Gate: MM lagged 1 day (uses yesterday's close) — conservative, no peek.
3. ✅ Funding: accrued t→t+1 with the held weight — aligned, no peek.
4. 🐛 **FOUND (minor): eligibility required tomorrow's price to exist** (`C.shift(-1).notna()`) —
   a genuine 1-day peek that only bites at exchange-outage days (the Feb/Mar-2022 gaps on 4 assets).
   Impact tiny but real. **v3 fix:** forward-fill closes post-listing (position carries through an
   outage; P&L realizes on resume); eligibility uses only past/today info.
5. ⚠️ Flagged, unfixable: universe = today's 12 majors → mild survivorship (no LUNA/FTT). All 12
   were majors pre-2020 so modest; noted in README caveats.

**Purge/embargo — explained & applied:** purge/embargo matter when a TRAINED MODEL's labels overlap
the evaluation window (ML). Here nothing is trained — cells are fixed rules; daily returns are
point-in-time. The only leakage channel is the selection window touching the deployment month, so
v3 adds a **1-day embargo** between the walk-forward ranking window and the traded month (cheap,
closes the channel). Heavy AFML-style purging is not applicable to this design.

## 3. Walk-forward mechanics (owner asked: is ours best?)

Current method = monthly re-pick the single best cell by trailing-2yr Sharpe. Known result: fine on
36 cells (v1: 0.89), OVERFITS on 1000s (v2: 0.23) — argmax over a huge grid chases noise. v3 compares
four deployment modes honestly:
- **FIXED** — pick nothing; every cell stands alone (grid breadth = the robustness evidence).
- **WF-best** — monthly argmax by trailing-2yr **Calmar with a trailing maxDD≤35% gate** (owner's
  metric priorities), 1-day embargo.
- **WF-ens10** — monthly **top-10 ensemble** (average of the 10 best cells): selection-noise-robust,
  expected to beat argmax on a big grid.
- **Rank-persistence study** — every 6mo: rank all cells on trailing 2yr, measure next 6mo of top-
  vs bottom-decile. Answers "does past cell rank predict future?" across ~6 windows, not one.
Holdout: last-2y kept as the headline window (unchanged, comparable to v1/v2), PLUS the rolling
6-mo windows above so the verdict never rests on one split.

## 4. Selection criteria for the warriors (owner directive)

G1 gate: full-span **maxDD ≤ 35%** (and shown per-cell). Rank G1-passers by **compound (KING)**,
with **Calmar** and maxDD displayed and weighed; Sharpe/PSR reported. Held-out + lag-stress columns
on every warrior. Deliver top ~8 with full spec + plain-language "how it works".

## 5. Outputs
`v3/reports/grid.csv`, `v3/reports/summary.md` (grid breadth, WF modes, rank persistence, warriors).
