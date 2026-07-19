"""kidze-trend v2 — extended backtest: 1800-day span, expanded grid, 7 gate arms, daily+weekly.

Per owner (2026-07-19): start = last data − 1800 days (~4.9yr); 12 majors; perp prices + funding;
20bps round-trip; NO leverage; market-neutral XS momentum × BTC Mayer-Multiple regime gate.
Gate ARMS (size multiplier vs MM = BTC/SMA):
  none        : always full (baseline — proves the gate's value)
  hard        : on/off, anti-whipsaw bands (>=1.05 on, <=0.95 off, hold between)
  soft-0.25/0.50/0.75 : full in bull, k-size in bear (never fully off)
  cont        : smooth — ramp 0.8->1.0, full 1.0-2.4, TRIM to 0.3 above 2.4 (froth)
  cont_notrim : smooth ramp, NO froth trim (isolates the trim's value)
Cell = fixed (L, n, SMA, gate-arm, rebalance). Grid = 8×4×5×7×2 = 2240.
"""
import numpy as np
import pandas as pd
from scipy.stats import norm, skew, kurtosis

RAW = r"C:\kidze-trend\data\raw"
V2 = r"C:\kidze-trend\v2"
UNIVERSE = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT",
            "BNBUSDT", "AVAXUSDT", "LINKUSDT", "LTCUSDT", "DOTUSDT", "NEARUSDT"]
COST = 0.0010
MIN_HIST_D = 180
LOOKBACKS = [7, 14, 21, 30, 45, 60, 90, 120]
NLEGS = [2, 3, 4, 5]
SMAS = [100, 150, 200, 250, 300]
ARMS = ["none", "hard", "soft-0.25", "soft-0.5", "soft-0.75", "cont", "cont_notrim"]
REBALS = ["daily", "weekly"]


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
    return C, pd.DataFrame(cums).reindex(C.index)


def xs_weights(C, L, n):
    r_l = C / C.shift(L) - 1
    ages = pd.DataFrame({s: np.arange(len(C)) for s in UNIVERSE}, index=C.index)
    elig = C.notna() & C.shift(L).notna() & C.shift(-1).notna() & (ages >= MIN_HIST_D)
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


def gate_mult(btc, sma_win, arm):
    mm = (btc / btc.rolling(sma_win, min_periods=sma_win // 2).mean()).shift(1)
    x = mm.to_numpy()
    if arm == "none":
        g = np.ones(len(x))
    elif arm.startswith("soft"):
        k = float(arm.split("-")[1])
        g = np.where(x >= 1.0, 1.0, k)
    elif arm == "hard":                                   # anti-whipsaw bands, stateful
        g = np.zeros(len(x)); st = 0.0
        for i in range(len(x)):
            if np.isfinite(x[i]):
                if x[i] >= 1.05:
                    st = 1.0
                elif x[i] <= 0.95:
                    st = 0.0
            g[i] = st
    else:                                                 # cont / cont_notrim
        g = np.where(x < 1.0, np.clip((x - 0.8) / 0.2, 0, 1), 1.0)
        if arm == "cont":
            g = np.where(x > 2.4, np.clip(1 - (x - 2.4) / 0.6, 0.3, 1.0), g)
    g = np.where(np.isfinite(x), g, 0.0)
    return pd.Series(g, index=btc.index)


def cell_ret(W, CUM, gate, rebal, C):
    Wg = W.mul(gate, axis=0)
    if rebal == "weekly":
        mask = C.index.dayofweek == 0
        Wg = Wg.where(pd.Series(mask, index=C.index), np.nan).ffill().fillna(0.0)
    price = (Wg * (C.pct_change().shift(-1))).sum(axis=1)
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
    return dict(cagr=cagr, sharpe=sh, maxdd=dd,
                calmar=(cagr / abs(dd)) if dd < 0 else np.nan, psr=psr, total=eq.iloc[-1] - 1)


def main():
    C, CUM = load()
    START = (C.index.max() - pd.Timedelta(days=1800)).normalize()
    SPLIT = (C.index.max() - pd.Timedelta(days=730)).normalize()
    btc = C["BTCUSDT"]
    print(f"panel {C.shape} | start {START.date()} (last {C.index.max().date()} - 1800d), "
          f"held-out from {SPLIT.date()}", flush=True)

    Wcache = {(L, n): xs_weights(C, L, n) for L in LOOKBACKS for n in NLEGS}
    Gcache = {(sma, arm): gate_mult(btc, sma, arm) for sma in SMAS for arm in ARMS}
    print(f"weights {len(Wcache)}, gates {len(Gcache)}", flush=True)

    rows, series = [], {}
    for L in LOOKBACKS:
        for n in NLEGS:
            for sma in SMAS:
                for arm in ARMS:
                    for rb in REBALS:
                        r = cell_ret(Wcache[(L, n)], CUM, Gcache[(sma, arm)], rb, C)
                        r = r[r.index >= START]
                        st = stats(r)
                        if st is None:
                            continue
                        so = stats(r[r.index >= SPLIT])
                        key = (L, n, sma, arm, rb)
                        series[key] = r
                        rows.append(dict(L=L, n=n, sma=sma, arm=arm, rebal=rb, **st,
                                         oos_sharpe=(so["sharpe"] if so else np.nan),
                                         oos_total=(so["total"] if so else np.nan)))
    g = pd.DataFrame(rows)
    g.to_csv(rf"{V2}\reports\grid.csv", index=False)
    print(f"cells populated: {len(g)}/{8*4*5*7*2}", flush=True)

    # walk-forward monthly selection across ALL cells
    months = pd.date_range(START, C.index.max(), freq="MS", tz="UTC")
    wf = pd.Series(0.0, index=C.index)
    keys = list(series)
    for m in months:
        tr0, nxt = m - pd.DateOffset(years=2), m + pd.DateOffset(months=1)
        best, bs = None, -1e9
        for k in keys:
            s = series[k]; ss = s[(s.index >= tr0) & (s.index < m)].dropna()
            if len(ss) < 250 or ss.std() == 0:
                continue
            sh = ss.mean() / ss.std()
            if sh > bs:
                bs, best = sh, k
        if best:
            sb = series[best]
            seg = sb[(sb.index >= m) & (sb.index < nxt)]
            wf.loc[seg.index] = seg.values
    wf = wf[wf.index >= START]
    wf_f, wf_o = stats(wf), stats(wf[wf.index >= SPLIT])

    L2 = ["# kidze-trend v2 — extended (1800d), expanded grid, 7 gate arms", "",
          f"span {START.date()}→{C.index.max().date()} (~{(C.index.max()-START).days/365.25:.1f}yr); "
          f"12 majors; funding; 20bps RT; no leverage; held-out from {SPLIT.date()}.", "",
          "## GATE-ARM HEAD-TO-HEAD (all cells per arm; the key comparison)", "```",
          f"{'arm':12s} {'nCells':>6s} {'%pos':>6s} {'medSh':>7s} {'bestSh':>7s} {'medCAGR':>8s} {'oos_medSh':>9s}"]
    for arm in ARMS:
        s = g[g["arm"] == arm]
        L2.append(f"{arm:12s} {len(s):>6d} {(s['sharpe']>0).mean():>6.0%} {s['sharpe'].median():>7.2f} "
                  f"{s['sharpe'].max():>7.2f} {s['cagr'].median():>+8.1%} {s['oos_sharpe'].median():>9.2f}")
    L2 += ["```", "",
           "## Rebalance daily vs weekly (median Sharpe, all arms)", "```"]
    for rb in REBALS:
        s = g[g["rebal"] == rb]
        L2.append(f"{rb:7s}: median Sharpe {s['sharpe'].median():.2f}, %positive {(s['sharpe']>0).mean():.0%}, "
                  f"median CAGR {s['cagr'].median():+.1%}")
    L2 += ["```", "",
           f"## Walk-forward selected (across all {len(keys)} cells)", "```",
           f"full: CAGR {wf_f['cagr']:+.1%}, Sharpe {wf_f['sharpe']:.2f}, maxDD {wf_f['maxdd']:+.0%}, PSR {wf_f['psr']:.2f}",
           f"held-out: CAGR {wf_o['cagr']:+.1%}, Sharpe {wf_o['sharpe']:.2f}" if wf_o else "held-out n/a",
           "```", "",
           f"## Grid breadth: {(g['sharpe']>0).mean():.0%} of {len(g)} cells Sharpe>0; "
           f"{(g['sharpe']>0.5).mean():.0%} Sharpe>0.5; {(g['sharpe']>1.0).mean():.0%} Sharpe>1.0", "",
           "## Top 15 cells by Sharpe (full span)", "```",
           g.sort_values("sharpe", ascending=False).head(15)[
               ["L", "n", "sma", "arm", "rebal", "cagr", "sharpe", "maxdd", "calmar", "psr", "oos_sharpe"]
           ].round(3).to_string(index=False), "```"]
    with open(rf"{V2}\reports\summary.md", "w", encoding="utf-8") as fh:
        fh.write("\n".join(L2))
    print("\n".join(L2), flush=True)


if __name__ == "__main__":
    main()
