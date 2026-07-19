import sys; sys.path.insert(0, r"C:\kidze-trend\scripts")
import numpy as np, pandas as pd, validate as V
ORIG = list(V.UNIVERSE)
def run(uni):
    V.UNIVERSE = uni
    C, CUM = V.load(); btc = C["BTCUSDT"]
    series = {}
    for sma in V.SMAS:
        gate = (btc > btc.rolling(sma, min_periods=sma//2).mean()).shift(1).fillna(False)
        for L in V.LOOKBACKS:
            for n in V.NLEGS:
                series[(L,n,sma)] = V.config_ret(C, CUM, gate, L, n)
    months = pd.date_range(V.START, C.index.max(), freq="MS", tz="UTC")
    wf = pd.Series(0.0, index=C.index)
    for m in months:
        tr0 = m - pd.DateOffset(years=2); nxt = m + pd.DateOffset(months=1)
        best, bs = None, -1e9
        for cfg, s in series.items():
            ss = s[(s.index>=tr0)&(s.index<m)].dropna()
            if len(ss) < 250 or ss.std()==0: continue
            sh = ss.mean()/ss.std()
            if sh > bs: bs, best = sh, cfg
        if best:
            seg = series[best][(C.index>=m)&(C.index<nxt)]; wf.loc[seg.index] = seg.values
    wf = wf[wf.index>=V.START]
    grid = pd.DataFrame([V.stats(s[s.index>=V.START]) or {} for s in series.values()])
    wf_f, wf_o = V.stats(wf[wf.index>=V.START]), V.stats(wf[wf.index>=V.SPLIT])
    bestfix = grid.loc[grid['sharpe'].idxmax()]
    return wf_f, wf_o, grid, bestfix
for name, uni in [("12-major", ORIG[:12]), ("24-wide", ORIG)]:
    wf_f, wf_o, grid, bf = run(uni)
    print(f"\n=== {name} ({len(uni)} assets) ===")
    print(f"  WF-selected full4: CAGR {wf_f['cagr']:+.1%} Sharpe {wf_f['sharpe']:.2f} DD {wf_f['maxdd']:+.0%} | "
          f"held-out: CAGR {wf_o['cagr']:+.1%} Sharpe {wf_o['sharpe']:.2f}")
    print(f"  grid: {(grid['cagr']>0).mean():.0%} positive, median Sharpe {grid['sharpe'].median():.2f}, "
          f"best-fixed Sharpe {bf['sharpe']:.2f} (CAGR {bf['cagr']:+.1%})")
