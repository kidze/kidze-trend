"""kidze-trend v5 — fresh-data revalidation (SPEC: v5/SPEC.md). NO new research:
v3's exact grid methodology on refreshed data + the TOP20 live-ensemble view.
Imports validate_v3 (untouched parity reference) for load/xs_weights/cell_ret/stats.
Run: python scripts/validate_v5.py"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, r"C:\kidze-trend\scripts")
sys.path.insert(0, r"C:\kidze-trend\live")
import validate_v3 as BT                 # noqa: E402
import config as CFG                     # noqa: E402

V5 = r"C:\kidze-trend\v5"
ANN = np.sqrt(365.25)


def sortino(r):
    dn = np.sqrt(np.mean(np.minimum(r, 0.0) ** 2))
    return float(r.mean() / dn * ANN) if dn > 0 else np.nan


def full_stats(r, label):
    """v3 stats + sortino + exposure, as a report row. r = daily net returns (already span-cut)."""
    st = BT.stats(r)
    if st is None:
        return None
    st["sortino"] = sortino(pd.to_numeric(r, errors="coerce").dropna().astype(float))
    st["exposure"] = float((r.abs() > 0).mean())
    st["label"] = label
    return st


def fmt_row(st):
    return (f"{st['label']:<26} total {st['total']:+8.1%}  CAGR {st['cagr']:+7.1%}  "
            f"Sortino {st['sortino']:5.2f}  Sharpe {st['sharpe']:5.2f}  maxDD {st['maxdd']:+6.1%}  "
            f"Calmar {st['calmar']:5.2f}  PSR {st['psr']:.3f}  exp {st['exposure']:.0%}")


def main():
    C, Cff, CUM = BT.load()
    end = C.index.max()
    START = (end - pd.Timedelta(days=1800)).normalize()
    SPLIT = (end - pd.Timedelta(days=730)).normalize()
    FREEZE = pd.Timestamp("2026-07-19", tz="UTC")
    print(f"v5 span {START.date()} -> {end.date()}, held-out from {SPLIT.date()}", flush=True)

    btc = Cff["BTCUSDT"]
    gates = {}
    for sma in BT.SMAS:
        mm = (btc / btc.rolling(sma, min_periods=sma).mean()).shift(1)
        gates[sma] = pd.Series(np.where(np.isfinite(mm), (mm >= 1.0).astype(float), 0.0), index=C.index)
    Wc = {(L, n): BT.xs_weights(C, Cff, L, n) for L in BT.LOOKBACKS for n in BT.NLEGS}
    print(f"weights {len(Wc)}, gates {len(gates)}", flush=True)

    # ---- full 315-cell grid on fresh data ----
    series, rows = {}, []
    for (L, n), W in Wc.items():
        for sma in BT.SMAS:
            r = BT.cell_ret(W, gates[sma], Cff, CUM)
            r = r[r.index >= START]
            st = BT.stats(r)
            if st is None:
                continue
            so = BT.stats(r[r.index >= SPLIT])
            series[(L, n, sma)] = r
            rows.append(dict(L=L, n=n, sma=sma, **st, sortino=sortino(r.dropna()),
                             g1=bool(st["maxdd"] >= -0.35),
                             oos_total=(so["total"] if so else np.nan),
                             oos_sharpe=(so["sharpe"] if so else np.nan),
                             oos_maxdd=(so["maxdd"] if so else np.nan)))
    g = pd.DataFrame(rows)
    g.to_csv(rf"{V5}\reports\grid.csv", index=False)

    # ---- TOP20 live ensemble (the deployed book) ----
    missing = [k for k in CFG.TOP20 if tuple(k) not in series]
    if missing:
        raise SystemExit(f"TOP20 cells missing from grid: {missing}")
    R = pd.concat([series[tuple(k)] for k in CFG.TOP20], axis=1)
    r_ens = R.mean(axis=1)

    # netted book turnover (what the live engine actually trades) vs per-cell average
    Wens = sum(Wc[(L, n)].mul(gates[sma], axis=0) for (L, n, sma) in CFG.TOP20) / len(CFG.TOP20)
    span = Wens.index >= START
    turn_net = float(Wens.diff().abs().sum(axis=1)[span].mean())
    turn_avg = float(np.mean([Wc[(L, n)].mul(gates[sma], axis=0).diff().abs().sum(axis=1)[span].mean()
                              for (L, n, sma) in CFG.TOP20]))

    st_full = full_stats(r_ens[r_ens.index >= START], "TOP20 continuous")
    st_oos = full_stats(r_ens[r_ens.index >= SPLIT], "TOP20 held-out(2y)")
    seg = r_ens[(r_ens.index >= FREEZE)]
    seg_total = float((1 + seg).prod() - 1)
    seg_days_on = int((seg.abs() > 0).sum())

    yr = (1 + r_ens[r_ens.index >= START]).groupby(r_ens[r_ens.index >= START].index.year).prod() - 1

    # elite reference cells (v3/v4 recommendations), fresh-data readings
    refs = []
    for key in [(60, 3, 200), (90, 3, 120), (21, 6, 120), (14, 2, 100)]:
        if key in series:
            st = full_stats(series[key], f"cell {key}")
            if st:
                refs.append(st)

    # ---- acceptance (SPEC) ----
    acc = {
        "A1 ens positive full+oos": st_full["total"] > 0 and st_oos["total"] > 0,
        "A1 ens oos Sharpe >= 0.7": st_oos["sharpe"] >= 0.7,
        "A1 ens maxDD >= -25% (full)": st_full["maxdd"] >= -0.25,
        "A2 grid Sharpe>0 >= 95%": float((g["sharpe"] > 0).mean()) >= 0.95,
        "A3 freeze segment ~flat (|ret|<2%)": abs(seg_total) < 0.02,
    }

    L2 = [f"# kidze-trend v5 — fresh-data revalidation ({START.date()} -> {end.date()}, "
          f"held-out from {SPLIT.date()})", "",
          f"data refreshed through {end.date()} (scripts/update_data.py, full re-download, 12 majors)", "",
          "## TOP20 live ensemble (deployed book; mean of per-cell NET returns — cost-conservative)", "```",
          fmt_row(st_full), fmt_row(st_oos), "",
          f"turnover/day: netted book {turn_net:.1%} of equity vs per-cell avg {turn_avg:.1%} "
          f"(netting advantage — sim charges the HIGHER one)",
          f"per-year: " + "  ".join(f"{y}:{v:+.0%}" for y, v in yr.items()), "",
          f"freeze-period check 2026-07-19 -> {end.date()}: total {seg_total:+.2%} "
          f"({seg_days_on}/{len(seg)} days with positions)", "```", "",
          "## Grid health (315 cells, v3 methodology, fresh data)", "```",
          f"cells {len(g)} | Sharpe>0 {(g['sharpe'] > 0).mean():.0%} | Sharpe>1 {(g['sharpe'] > 1).mean():.0%} | "
          f"G1 (maxDD<=35%) {(g['g1']).mean():.0%} | median Calmar {g['calmar'].median():.2f}",
          f"(v3 on 2026-07 data was: 100% / 47% / 84% / median Calmar ~1.0-1.4 family)", "```", "",
          "## Reference cells on fresh data (v3/v4 recommendations — NOT re-picking)", "```"]
    L2 += [fmt_row(st) for st in refs]
    L2 += ["```", "", "## Acceptance (SPEC v5)", "```"]
    L2 += [f"{'PASS' if ok else '### FAIL'}  {k}" for k, ok in acc.items()]
    L2 += ["```", ""]
    ok_all = all(acc.values())
    L2 += [f"**VERDICT: {'PASS — cleared for shadow deploy' if ok_all else 'FAIL — STOP, report to owner'}**"]
    out = "\n".join(L2)
    with open(rf"{V5}\reports\summary.md", "w", encoding="utf-8") as fh:
        fh.write(out)
    print(out, flush=True)
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
