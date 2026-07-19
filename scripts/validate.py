"""kidze-trend v1 VALIDATION — proper walk-forward validation of XS-momentum × BTC-bull gate.

Beyond the earlier verification, this adds what a real validation needs:
  - WIDER universe (24 liquid Lighter perps, point-in-time joining).
  - WALK-FORWARD parameter selection: at each month, pick the config with best TRAILING-2yr Sharpe
    (only past data), trade it the next month, aggregate the forward-only returns. This is the
    honest 'what you'd actually get deploying it' — no look-ahead in parameter choice.
  - FUNDING included (momentum is long the pumped winners -> pays funding -> a real drag).
  - FLAT 10bps/side (20bps round-trip) cost (owner's conservative number). No vol-target leverage
    (unlevered dollar-neutral book -> Sharpe/PSR are the honest scale-free metrics).
  - Multiplicity-honest: report the full config grid breadth + the WF-selected deployable result.
BACKTEST ONLY. No paper/live.
"""
import numpy as np
import pandas as pd
from scipy.stats import norm, skew, kurtosis

RAW = r"C:\kidze-trend\data\raw"
V1 = r"C:\kidze-trend\v1"
UNIVERSE = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT", "BNBUSDT", "AVAXUSDT",
            "LINKUSDT", "LTCUSDT", "DOTUSDT", "NEARUSDT", "BCHUSDT", "XLMUSDT", "TRXUSDT", "UNIUSDT",
            "FILUSDT", "ICPUSDT", "AAVEUSDT", "APTUSDT", "ARBUSDT", "OPUSDT", "SUIUSDT", "SEIUSDT"]
COST = 0.0010                 # 10bps/side = 20bps round trip (owner conservative)
MIN_HIST_D = 180
START = pd.Timestamp("2022-07-19", tz="UTC")
SPLIT = pd.Timestamp("2024-07-19", tz="UTC")
LOOKBACKS = [14, 30, 60, 90]
NLEGS = [2, 3, 4]
SMAS = [150, 200, 250]


def load():
    closes, cums = {}, {}
    for s in UNIVERSE:
        k = pd.read_parquet(rf"{RAW}\{s}_1h.parquet")
        c = k.set_index(pd.to_datetime(k["open_time"], unit="ms", utc=True))["close"].resample("1D").last()
        closes[s] = c
        fu = pd.read_parquet(rf"{RAW}\{s}_funding.parquet").sort_values("fundingTime")
        ft = pd.to_datetime(fu["fundingTime"], unit="ms", utc=True)
        rate = pd.Series(fu["fundingRate"].to_numpy(), index=ft)
        rate = rate[~rate.index.duplicated()]
        cums[s] = rate.cumsum().reindex(rate.index.union(c.index)).ffill().reindex(c.index).fillna(0.0)
    C = pd.DataFrame(closes).sort_index()
    CUM = pd.DataFrame(cums).reindex(C.index)
    return C, CUM


def xs_weights(C, L, n):
    r_l = C / C.shift(L) - 1
    ages = pd.DataFrame({s: np.arange(len(C)) for s in UNIVERSE}, index=C.index)
    elig = C.notna() & C.shift(L).notna() & C.shift(-1).notna() & (ages >= MIN_HIST_D)
    rl = r_l.where(elig)
    W = pd.DataFrame(0.0, index=C.index, columns=UNIVERSE)
    arr = rl.to_numpy()
    Wn = W.to_numpy()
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


def config_ret(C, CUM, btc_gate, L, n):
    W = xs_weights(C, L, n).mul(btc_gate.astype(float), axis=0)
    price = (W * (C.pct_change().shift(-1))).sum(axis=1)
    fund = (-W * (CUM.diff().shift(-1))).sum(axis=1)          # long pays +funding => -w*dfund
    cost = (W.diff().abs() * COST).sum(axis=1)
    return (price + fund - cost).astype(float)


def stats(r):
    r = pd.to_numeric(r, errors="coerce").dropna().astype(float)
    if len(r) < 60 or r.abs().sum() == 0:
        return None
    eq = (1 + r).cumprod()
    yrs = (r.index[-1] - r.index[0]).days / 365.25
    ann_ret = eq.iloc[-1] ** (1 / yrs) - 1 if eq.iloc[-1] > 0 else -1
    dd = (eq / eq.cummax() - 1).min()
    sh = r.mean() / r.std() * np.sqrt(365.25) if r.std() > 0 else np.nan
    w = eq.resample("1W").last().ffill().pct_change().dropna().astype(float)
    psr = np.nan
    if len(w) >= 12 and w.std() > 0:
        srw = w.mean() / w.std()
        g3, g4 = skew(w), kurtosis(w, fisher=False)
        psr = float(norm.cdf(np.sqrt(len(w) - 1) * srw / np.sqrt(max(1 - g3 * srw + (g4 - 1) / 4 * srw**2, 1e-9))))
    return dict(cagr=ann_ret, sharpe=sh, maxdd=dd, psr=psr, total=eq.iloc[-1] - 1)


def sub(r, a, b=None):
    x = r[r.index >= a]
    return x[x.index < b] if b is not None else x


def main():
    C, CUM = load()
    btc = C["BTCUSDT"]
    print(f"daily panel {C.shape[0]} x {C.shape[1]} | {C.index.min().date()} -> {C.index.max().date()}", flush=True)
    print(f"assets w/ >=2yr history at OOS start: "
          f"{int((C.loc[:START].notna().sum() > 730).sum())}/{len(UNIVERSE)}", flush=True)

    # precompute each config's daily return series (gated), keyed by (L,n,sma)
    series = {}
    for sma in SMAS:
        gate = (btc > btc.rolling(sma, min_periods=sma // 2).mean()).shift(1).fillna(False)
        for L in LOOKBACKS:
            for n in NLEGS:
                series[(L, n, sma)] = config_ret(C, CUM, gate, L, n)
    cfgs = list(series)
    print(f"configs: {len(cfgs)}", flush=True)

    # WALK-FORWARD monthly selection: pick best trailing-2yr Sharpe, trade next month
    months = pd.date_range(START, C.index.max(), freq="MS", tz="UTC")
    wf = pd.Series(0.0, index=C.index)
    picks = []
    for m in months:
        tr0, tr1 = m - pd.DateOffset(years=2), m
        nxt = m + pd.DateOffset(months=1)
        best, bs = None, -np.inf
        for cfg in cfgs:
            s = sub(series[cfg], tr0, tr1).dropna()
            if len(s) < 250 or s.std() == 0:
                continue
            sh = s.mean() / s.std()
            if sh > bs:
                bs, best = sh, cfg
        if best is None:
            continue
        seg = series[best][(C.index >= m) & (C.index < nxt)]
        wf.loc[seg.index] = seg.values
        picks.append((m, best))
    wf = wf[wf.index >= START]

    # reports
    wf_full = stats(sub(wf, START))
    wf_oos = stats(sub(wf, SPLIT))
    grid_oos = pd.DataFrame([{**dict(L=c[0], n=c[1], sma=c[2]), **(stats(sub(series[c], START)) or {})} for c in cfgs])
    ewb = pd.concat([C[s] / C[s].dropna().iloc[0] for s in UNIVERSE], axis=1).mean(axis=1)

    L = ["# kidze-trend v1 — VALIDATION (walk-forward, wider universe, funding + 10bps/side)", "",
         f"24-asset universe; 20bps round-trip; funding included; NO leverage; BACKTEST ONLY.",
         f"benchmark EW basket: full-4yr {ewb[ewb.index>=START].iloc[-1]/ewb[ewb.index>=START].iloc[0]-1:+.0%}, "
         f"OOS-2yr {ewb[ewb.index>=SPLIT].iloc[-1]/ewb[ewb.index>=SPLIT].iloc[0]-1:+.0%}", "",
         "## WALK-FORWARD SELECTED (the honest deployable result — params picked only from past data)",
         "```",
         f"full 4yr (2022-07->2026): CAGR {wf_full['cagr']:+.1%}, Sharpe {wf_full['sharpe']:.2f}, "
         f"maxDD {wf_full['maxdd']:+.1%}, PSR {wf_full['psr']:.3f}, total {wf_full['total']:+.0%}",
         f"held-out (2024-07->2026): CAGR {wf_oos['cagr']:+.1%}, Sharpe {wf_oos['sharpe']:.2f}, "
         f"maxDD {wf_oos['maxdd']:+.1%}, PSR {wf_oos['psr']:.3f}, total {wf_oos['total']:+.0%}" if wf_oos else "held-out: n/a",
         "```", "",
         "## Yearly (walk-forward selected)", "```"]
    yr = (1 + sub(wf, START)).groupby(sub(wf, START).index.year).prod() - 1
    L += ["  " + "  ".join(f"{y}:{v:+.0%}" for y, v in yr.items()), "```", "",
          "## Config-grid breadth (multiplicity-honest: how many of 36 configs work over full 4yr?)",
          f"- configs positive (CAGR>0): {(grid_oos['cagr']>0).mean():.0%}  |  median CAGR {grid_oos['cagr'].median():+.1%}  "
          f"|  median Sharpe {grid_oos['sharpe'].median():.2f}",
          f"- Sharpe>0.5: {(grid_oos['sharpe']>0.5).mean():.0%}  |  Sharpe>1.0: {(grid_oos['sharpe']>1.0).mean():.0%}", "",
          "## Config grid (full-4yr, all 36)", "```",
          grid_oos.sort_values("sharpe", ascending=False).round(3).to_string(index=False), "```", "",
          "## Most-selected configs by the walk-forward", "```"]
    pc = pd.Series([p[1] for p in picks]).value_counts().head(6)
    L += [f"  {c}: {v} months" for c, v in pc.items()]
    L += ["```"]
    with open(rf"{V1}\reports\validation.md", "w", encoding="utf-8") as fh:
        fh.write("\n".join(L))
    print("\n".join(L), flush=True)


if __name__ == "__main__":
    main()
