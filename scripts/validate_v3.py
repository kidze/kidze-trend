"""kidze-trend v3 — granular grid, audit fixes, improved WF mechanics. See v3/SPEC.md.

Fixes vs v2: no tomorrow-peek eligibility (ffill closes; position carries through outages);
1-day embargo between WF ranking window and traded month; selection by Calmar with trailing
maxDD<=35% gate (owner metric priorities); WF top-10 ensemble vs argmax; rank-persistence study;
1-day execution-lag stress on warriors. Gate locked hard@MM>=1.0, daily rebalance, 20bps RT.
"""
import numpy as np
import pandas as pd
from scipy.stats import norm, skew, kurtosis

RAW = r"C:\kidze-trend\data\raw"
V3 = r"C:\kidze-trend\v3"
UNIVERSE = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT",
            "BNBUSDT", "AVAXUSDT", "LINKUSDT", "LTCUSDT", "DOTUSDT", "NEARUSDT"]
COST = 0.0010
MIN_HIST_D = 180
LOOKBACKS = [14, 21, 28, 35, 42, 50, 60, 75, 90]
NLEGS = [2, 3, 4, 5, 6]
SMAS = [50, 75, 100, 120, 150, 175, 200]
TOPK = 10


def load():
    closes, cums = {}, {}
    for s in UNIVERSE:
        k = pd.read_parquet(rf"{RAW}\{s}_1h.parquet")
        c = k.set_index(pd.to_datetime(k["open_time"], unit="ms", utc=True))["close"].resample("1D").last()
        closes[s] = c
        fu = pd.read_parquet(rf"{RAW}\{s}_funding.parquet").sort_values("fundingTime")
        rate = pd.Series(fu["fundingRate"].to_numpy(),
                         index=pd.to_datetime(fu["fundingTime"], unit="ms", utc=True))
        rate = rate[~rate.index.duplicated()]
        cums[s] = rate.cumsum().reindex(rate.index.union(c.index)).ffill().reindex(c.index).fillna(0.0)
    C = pd.DataFrame(closes).sort_index()
    Cff = C.ffill()                                   # audit fix: carry through outages, no tomorrow-peek
    return C, Cff, pd.DataFrame(cums).reindex(C.index)


def xs_weights(C, Cff, L, n):
    r_l = Cff / Cff.shift(L) - 1
    age_ok = {}
    for s in UNIVERSE:
        fv = C[s].first_valid_index()
        age_ok[s] = (C.index - fv).days >= MIN_HIST_D if fv is not None else np.zeros(len(C), bool)
    elig = Cff.notna() & Cff.shift(L).notna() & pd.DataFrame(age_ok, index=C.index)
    rl = r_l.where(elig)
    Wn = np.zeros((len(C), len(UNIVERSE)))
    cols = {s: i for i, s in enumerate(UNIVERSE)}
    for t in range(len(C)):
        row = rl.iloc[t].dropna()
        if len(row) < 2 * n:
            continue
        srt = row.sort_values()
        for s in srt.index[-n:]:
            Wn[t, cols[s]] = 0.5 / n
        for s in srt.index[:n]:
            Wn[t, cols[s]] = -0.5 / n
    return pd.DataFrame(Wn, index=C.index, columns=UNIVERSE)


def cell_ret(W, gate, Cff, CUM, lag=0):
    Wg = W.mul(gate, axis=0)
    if lag:
        Wg = Wg.shift(lag).fillna(0.0)
    price = (Wg * (Cff.pct_change().shift(-1))).sum(axis=1)
    fund = (-Wg * (CUM.diff().shift(-1))).sum(axis=1)
    cost = (Wg.diff().abs() * COST).sum(axis=1)
    return (price + fund - cost).astype(float)


def stats(r):
    r = pd.to_numeric(r, errors="coerce").dropna().astype(float)
    if len(r) < 100 or r.abs().sum() == 0:
        return None
    eq = (1 + r).cumprod()
    yrs = (r.index[-1] - r.index[0]).days / 365.25
    cagr = eq.iloc[-1] ** (1 / yrs) - 1 if eq.iloc[-1] > 0 else -1.0
    dd = (eq / eq.cummax() - 1).min()
    sh = r.mean() / r.std() * np.sqrt(365.25) if r.std() > 0 else np.nan
    w = eq.resample("1W").last().ffill().pct_change().dropna().astype(float)
    psr = np.nan
    if len(w) >= 12 and w.std() > 0:
        srw = w.mean() / w.std(); g3, g4 = skew(w), kurtosis(w, fisher=False)
        psr = float(norm.cdf(np.sqrt(len(w) - 1) * srw / np.sqrt(max(1 - g3 * srw + (g4 - 1) / 4 * srw**2, 1e-9))))
    return dict(total=eq.iloc[-1] - 1, cagr=cagr, sharpe=sh, maxdd=dd,
                calmar=(cagr / abs(dd)) if dd < 0 else np.nan, psr=psr)


def win_metrics(r, a, b):
    """trailing-window Calmar + maxDD for WF ranking."""
    x = r[(r.index >= a) & (r.index < b)].dropna()
    if len(x) < 250 or x.abs().sum() == 0:
        return None
    eq = (1 + x).cumprod()
    yrs = (x.index[-1] - x.index[0]).days / 365.25
    cagr = eq.iloc[-1] ** (1 / yrs) - 1 if eq.iloc[-1] > 0 else -1.0
    dd = (eq / eq.cummax() - 1).min()
    sh = x.mean() / x.std() if x.std() > 0 else -9
    return dict(calmar=(cagr / abs(dd)) if dd < 0 else np.nan, dd=dd, sharpe=sh)


def main():
    C, Cff, CUM = load()
    START = (C.index.max() - pd.Timedelta(days=1800)).normalize()
    SPLIT = (C.index.max() - pd.Timedelta(days=730)).normalize()
    btc = Cff["BTCUSDT"]
    print(f"v3 span {START.date()} -> {C.index.max().date()}, held-out from {SPLIT.date()}", flush=True)

    gates = {}
    for sma in SMAS:
        mm = (btc / btc.rolling(sma, min_periods=sma).mean()).shift(1)
        gates[sma] = pd.Series(np.where(np.isfinite(mm), (mm >= 1.0).astype(float), 0.0), index=C.index)
    Wc = {(L, n): xs_weights(C, Cff, L, n) for L in LOOKBACKS for n in NLEGS}
    print(f"weights {len(Wc)}, gates {len(gates)}", flush=True)

    series, rows = {}, []
    for (L, n), W in Wc.items():
        for sma in SMAS:
            r = cell_ret(W, gates[sma], Cff, CUM)
            r = r[r.index >= START]
            st = stats(r)
            if st is None:
                continue
            so = stats(r[r.index >= SPLIT])
            key = (L, n, sma)
            series[key] = r
            rows.append(dict(L=L, n=n, sma=sma, **st, g1=bool(st["maxdd"] >= -0.35),
                             oos_total=(so["total"] if so else np.nan),
                             oos_sharpe=(so["sharpe"] if so else np.nan),
                             oos_maxdd=(so["maxdd"] if so else np.nan)))
    g = pd.DataFrame(rows)
    g.to_csv(rf"{V3}\reports\grid.csv", index=False)
    print(f"cells {len(g)}/315 | Sharpe>0 {(g['sharpe']>0).mean():.0%} | G1 {(g['g1']).mean():.0%}", flush=True)

    # ---- WF modes (monthly, trailing 2yr, 1-day embargo, Calmar w/ DD<=35% gate) ----
    months = pd.date_range(START + pd.DateOffset(years=2), C.index.max(), freq="MS", tz="UTC")
    keys = list(series)

    def rank_cells(m):
        a, b = m - pd.DateOffset(years=2), m - pd.Timedelta(days=1)   # 1-day embargo
        scored = []
        for k in keys:
            wm = win_metrics(series[k], a, b)
            if wm is None or not np.isfinite(wm["calmar"]):
                continue
            ok = wm["dd"] >= -0.35
            scored.append((k, wm["calmar"], ok, wm["sharpe"]))
        passing = [x for x in scored if x[2]]
        pool = passing if passing else scored
        return sorted(pool, key=lambda x: -x[1])

    wf_best = pd.Series(0.0, index=C.index)
    wf_ens = pd.Series(0.0, index=C.index)
    picks = []
    for m in months:
        ranked = rank_cells(m)
        if not ranked:
            continue
        nxt = m + pd.DateOffset(months=1)
        sb = series[ranked[0][0]]
        seg = sb[(sb.index >= m) & (sb.index < nxt)]
        wf_best.loc[seg.index] = seg.values
        top = [k for k, _, _, _ in ranked[:TOPK]]
        ens = pd.concat([series[k][(series[k].index >= m) & (series[k].index < nxt)] for k in top], axis=1).mean(axis=1)
        wf_ens.loc[ens.index] = ens.values
        picks.append((m, ranked[0][0]))
    wf_best = wf_best[wf_best.index >= months[0]]
    wf_ens = wf_ens[wf_ens.index >= months[0]]

    # ---- rank persistence (every 6mo) ----
    pers = []
    for b0 in pd.date_range(START + pd.DateOffset(years=2), C.index.max() - pd.Timedelta(days=182), freq="182D", tz="UTC"):
        ranked = rank_cells(b0)
        if len(ranked) < 60:
            continue
        dec = max(len(ranked) // 10, 5)
        top, bot = [k for k, *_ in ranked[:dec]], [k for k, *_ in ranked[-dec:]]
        def fwd_sharpe(ks):
            vals = []
            for k in ks:
                x = series[k][(series[k].index >= b0) & (series[k].index < b0 + pd.Timedelta(days=182))].dropna()
                if len(x) > 60 and x.std() > 0:
                    vals.append(x.mean() / x.std() * np.sqrt(365.25))
            return np.nanmean(vals) if vals else np.nan
        pers.append((b0.date(), fwd_sharpe(top), fwd_sharpe(bot)))

    # ---- warriors: G1 pass, ranked by compound (KING), Calmar/maxDD weighed ----
    gg = g[g["g1"]].sort_values("total", ascending=False).head(8).copy()
    lag_col = []
    for _, r_ in gg.iterrows():
        key = (int(r_["L"]), int(r_["n"]), int(r_["sma"]))
        rl = cell_ret(Wc[(key[0], key[1])], gates[key[2]], Cff, CUM, lag=1)
        sl = stats(rl[rl.index >= START])
        lag_col.append(sl["total"] if sl else np.nan)
    gg["lag1_total"] = lag_col

    sb, se = stats(wf_best), stats(wf_ens)
    L2 = [f"# kidze-trend v3 — results ({START.date()} -> {C.index.max().date()}, held-out from {SPLIT.date()})", "",
          f"grid: {len(g)} cells | Sharpe>0: {(g['sharpe']>0).mean():.0%} | Sharpe>1: {(g['sharpe']>1).mean():.0%} | "
          f"G1 (maxDD<=35%): {(g['g1']).mean():.0%} | median Calmar {g['calmar'].median():.2f}", "",
          "## WF deployment modes (from START+2y, Calmar-ranked, DD-gated, 1d embargo)", "```",
          f"WF-best  : CAGR {sb['cagr']:+.1%}, Sharpe {sb['sharpe']:.2f}, maxDD {sb['maxdd']:+.0%}, Calmar {sb['calmar']:.2f}",
          f"WF-ens10 : CAGR {se['cagr']:+.1%}, Sharpe {se['sharpe']:.2f}, maxDD {se['maxdd']:+.0%}, Calmar {se['calmar']:.2f}",
          "```", "", "## Rank persistence (rank on trailing 2y -> next 6mo Sharpe, top vs bottom decile)", "```"]
    for d, t, b in pers:
        L2.append(f"{d}: top {t:+.2f}  bottom {b:+.2f}")
    tavg = np.nanmean([t for _, t, _ in pers]); bavg = np.nanmean([b for _, _, b in pers])
    L2 += [f"AVG : top {tavg:+.2f}  bottom {bavg:+.2f}", "```", "",
           "## WARRIORS (G1 maxDD<=35%, ranked by compound; Calmar & DD shown; lag1 = 1-day exec-lag stress)", "```",
           gg[["L", "n", "sma", "total", "cagr", "sharpe", "maxdd", "calmar", "psr",
               "oos_total", "oos_sharpe", "oos_maxdd", "lag1_total"]].round(3).to_string(index=False), "```", "",
           "## Most-picked by WF-best", "```"]
    pc = pd.Series([str(p[1]) for p in picks]).value_counts().head(6)
    L2 += [f"  {k}: {v} months" for k, v in pc.items()] + ["```"]
    # per-year of top warrior
    k0 = (int(gg.iloc[0]["L"]), int(gg.iloc[0]["n"]), int(gg.iloc[0]["sma"]))
    r0 = series[k0]
    yr = (1 + r0).groupby(r0.index.year).prod() - 1
    L2 += ["", f"## Top warrior {k0} per-year", "```",
           "  ".join(f"{y}:{v:+.0%}" for y, v in yr.items()), "```"]
    with open(rf"{V3}\reports\summary.md", "w", encoding="utf-8") as fh:
        fh.write("\n".join(L2))
    print("\n".join(L2), flush=True)


if __name__ == "__main__":
    main()
