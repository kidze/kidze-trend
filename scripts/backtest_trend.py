"""kidze-trend v1 -- regime-gated momentum + proper trend-following (2026-07-19).

Owner insight: momentum failed because it whipsawed in the CHOPPY 2024-26. If 'regime' = BTC
cycle/trend-state (causal, known), hard-code a filter that turns trend strategies ON only when
BTC is trending, OFF in chop. Tests whether that gate fixes the OOS failure.

Two strategies, each ungated vs regime-gated:
  MOM  = momentum (TS sign-of-trailing-return + XS rank), daily.
  TREND= proper trend-follower: per-asset multi-lookback Donchian breakout ensemble, inverse-vol
         position sizing, directional long/short.
Regime filters (causal, on BTC daily): (a) BULL = BTC > SMA200; (b) TREND = efficiency-ratio
ER30 > thr (|net move|/sum|moves|; high=trending, low=choppy). Gate = multiply positions by regime.

Daily clock. 4yr window 2022-07->2026-07. OOS = rank params on first-2yr, measure held-out last-2yr.
Costs = liquidity-tiered per-asset. Data (1h klines) referenced from kidze-carry.
"""
import numpy as np
import pandas as pd
from scipy.stats import norm, skew, kurtosis

RAW = r"C:\kidze-carry\data\raw"
V1 = r"C:\kidze-trend\v1"
UNIVERSE = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT",
            "BNBUSDT", "AVAXUSDT", "LINKUSDT", "LTCUSDT", "DOTUSDT", "NEARUSDT"]
TIER = np.array([3, 3, 3, 6, 6, 6, 6, 12, 12, 12, 12, 12], float) / 1e4
START = pd.Timestamp("2022-07-19", tz="UTC")
SPLIT = pd.Timestamp("2024-07-19", tz="UTC")
MIN_HIST_D = 180
TARGET_VOL = 0.30

MOM_LB = [7, 14, 30, 60]            # days
BREAKOUT_LB = [[10, 20, 40], [20, 40, 80]]   # Donchian ensembles (days)
ER_THR = [0.3, 0.4]                 # efficiency-ratio trend threshold
GATES = ["none", "bull", "trend"]   # regime filters


def load_daily():
    cols = {}
    for s in UNIVERSE:
        k = pd.read_parquet(rf"{RAW}\{s}_1h.parquet")
        c = k.set_index(pd.to_datetime(k["open_time"], unit="ms", utc=True))["close"].resample("1D").last()
        cols[s] = c
    return pd.DataFrame(cols).sort_index()


def regimes(px):
    btc = px["BTCUSDT"]
    sma200 = btc.rolling(200, min_periods=100).mean()
    bull = (btc > sma200).shift(1)                       # causal
    er = {}
    for w in [30]:
        net = btc.diff(w).abs()
        path = btc.diff().abs().rolling(w).sum()
        er[w] = (net / path).shift(1)
    return bull, er[30]


def ann_factor(idx):
    return 365.25 / max((idx[-1] - idx[0]).days / len(idx), 1e-9)


def stats(r):
    rr = pd.to_numeric(r, errors="coerce").dropna().astype(float)
    if len(rr) < 40 or rr.abs().sum() == 0:
        return None
    eq = (1 + rr).cumprod()
    yrs = (rr.index[-1] - rr.index[0]).days / 365.25
    total = eq.iloc[-1] - 1
    cagr = eq.iloc[-1] ** (1 / yrs) - 1 if yrs > 0.3 and eq.iloc[-1] > 0 else np.nan
    dd = (eq / eq.cummax() - 1).min()
    w = eq.resample("1W").last().ffill().pct_change().dropna().astype(float)
    sr = w.mean() / w.std() if w.std() > 0 else np.nan
    ps = np.nan
    if len(w) >= 10 and np.isfinite(sr):
        g3, g4 = skew(w), kurtosis(w, fisher=False)
        ps = float(norm.cdf(np.sqrt(len(w) - 1) * sr / np.sqrt(max(1 - g3 * sr + (g4 - 1) / 4 * sr**2, 1e-9))))
    return dict(total=total, cagr=cagr, dd=dd, sharpe=sr * np.sqrt(52) if np.isfinite(sr) else np.nan, psr=ps)


def wins(r):
    return {"full4": stats(r[r.index >= START]),
            "first2": stats(r[(r.index >= START) & (r.index < SPLIT)]),
            "oos2": stats(r[r.index >= SPLIT])}


def apply_gate(pos, gate, bull, ertrend):
    if gate == "bull":
        g = bull.reindex(pos.index).fillna(False).to_numpy()
        return pos * g[:, None]
    if gate == "trend":
        g = ertrend.reindex(pos.index).fillna(False).to_numpy()
        return pos * g[:, None]
    return pos


def portfolio(px, weights):
    """weights: DataFrame [T x A] target weights at t (applied to t->t+1 return). tiered cost on turnover."""
    ret = px.pct_change().shift(-1)                       # next-day return
    w = weights.reindex(px.index).fillna(0.0)
    gross = (w * ret).sum(axis=1)
    turn = w.diff().abs()
    cost = (turn * TIER * 2).sum(axis=1)
    r = (gross - cost)
    # vol-target the whole book (causal)
    rv = r.rolling(20, min_periods=10).std().shift(1) * np.sqrt(365.25)
    scale = (TARGET_VOL / rv).clip(upper=3.0).fillna(1.0)
    return r * scale


def mom_weights(px, lb, mode, n=3):
    r_l = px / px.shift(lb) - 1
    ages = pd.DataFrame({s: np.arange(len(px)) for s in UNIVERSE}, index=px.index)
    elig = px.notna() & px.shift(lb).notna() & (ages >= MIN_HIST_D)
    W = pd.DataFrame(0.0, index=px.index, columns=UNIVERSE)
    rl = r_l.where(elig)
    if mode == "TS":
        sgn = np.sign(rl)
        cnt = sgn.abs().sum(axis=1).replace(0, np.nan)
        W = sgn.div(cnt, axis=0).fillna(0.0)
    else:  # XS
        rank = rl.rank(axis=1)
        k = elig.sum(axis=1)
        for t in range(len(px)):
            if k.iloc[t] < 2 * n:
                continue
            row = rank.iloc[t].dropna().sort_values()
            losers, winners = row.index[:n], row.index[-n:]
            W.iloc[t, W.columns.get_indexer(winners)] = 0.5 / n
            W.iloc[t, W.columns.get_indexer(losers)] = -0.5 / n
    return W


def trend_weights(px, lbs):
    """multi-lookback Donchian breakout ensemble, inverse-vol sized, per asset."""
    rv = px.pct_change().rolling(30, min_periods=15).std().shift(1) * np.sqrt(365.25)
    sig = pd.DataFrame(0.0, index=px.index, columns=UNIVERSE)
    for lb in lbs:
        hh = px.rolling(lb).max().shift(1)
        ll = px.rolling(lb).min().shift(1)
        up = (px.shift(1) >= hh).astype(float)
        dn = (px.shift(1) <= ll).astype(float)
        state = (up - dn).replace(0, np.nan).ffill().fillna(0.0)   # hold until opposite breakout
        sig = sig.add(state, fill_value=0.0)
    sig = sig / len(lbs)                                            # -1..1 ensemble
    invvol = (TARGET_VOL / rv).clip(upper=3.0)
    W = (sig * invvol).fillna(0.0)
    ages = pd.DataFrame({s: np.arange(len(px)) for s in UNIVERSE}, index=px.index)
    W = W.where(ages >= MIN_HIST_D, 0.0)
    # normalize gross to ~1
    g = W.abs().sum(axis=1).replace(0, np.nan)
    return W.div(g, axis=0).fillna(0.0)


def main():
    px = load_daily()
    print(f"daily panel {px.shape[0]} x {px.shape[1]} | {px.index.min().date()} -> {px.index.max().date()}", flush=True)
    bull, er30 = regimes(px)
    rows = []
    for thr in ER_THR:
        ertrend = er30 > thr
        # MOMENTUM (TS + XS), ungated vs gated
        for mode in ["TS", "XS"]:
            for lb in MOM_LB:
                W = mom_weights(px, lb, mode)
                for gate in GATES:
                    Wg = apply_gate(W, gate, bull, ertrend)
                    r = portfolio(px, Wg)
                    w = wins(r)
                    if w["full4"] is None:
                        continue
                    rows.append(dict(strat=f"MOM-{mode}", lb=lb, ens="", er_thr=thr, gate=gate,
                                     **{f"{k}_{m}": (w[k][m] if w[k] else np.nan)
                                        for k in ["full4", "first2", "oos2"] for m in ["total", "sharpe"]},
                                     oos2_psr=(w["oos2"]["psr"] if w["oos2"] else np.nan)))
        # TREND-FOLLOWING, ungated vs gated
        for ens in BREAKOUT_LB:
            W = trend_weights(px, ens)
            for gate in GATES:
                Wg = apply_gate(W, gate, bull, ertrend)
                r = portfolio(px, Wg)
                w = wins(r)
                if w["full4"] is None:
                    continue
                rows.append(dict(strat="TREND", lb="", ens=str(ens), er_thr=thr, gate=gate,
                                 **{f"{k}_{m}": (w[k][m] if w[k] else np.nan)
                                    for k in ["full4", "first2", "oos2"] for m in ["total", "sharpe"]},
                                 oos2_psr=(w["oos2"]["psr"] if w["oos2"] else np.nan)))
    g = pd.DataFrame(rows)
    g.to_csv(rf"{V1}\reports\trend_grid.csv", index=False)

    L = ["# kidze-trend v1 -- regime-gated momentum + trend-following", "",
         "4yr (2022-07->2026-07). Gate = regime filter (bull=BTC>SMA200; trend=BTC efficiency-ratio>thr).", ""]
    # benchmark
    ewb = pd.concat([px[s] / px[s].dropna().iloc[0] for s in UNIVERSE], axis=1).mean(axis=1)
    L += [f"- benchmark EW-12 basket: full-4yr {ewb[ewb.index>=START].iloc[-1]/ewb[ewb.index>=START].iloc[0]-1:+.0%}; "
          f"OOS-2yr {ewb[ewb.index>=SPLIT].iloc[-1]/ewb[ewb.index>=SPLIT].iloc[0]-1:+.0%}", ""]

    # KEY: does the gate improve HELD-OUT OOS? compare gate vs none, matched
    L += ["## Does the REGIME GATE fix the OOS failure? (held-out OOS-2yr total, by gate)", "```"]
    for strat in ["MOM-TS", "MOM-XS", "TREND"]:
        s = g[g["strat"] == strat]
        line = f"{strat:8s}: "
        for gate in GATES:
            sg = s[s["gate"] == gate]
            line += f"{gate}={sg['oos2_total'].median():+.0%}(med) "
        L.append(line)
    L += ["```", "  (if trend/bull >> none, the regime gate works — the owner's hypothesis)", "",
          "## OOS-selection: rank on first-2yr, measure HELD-OUT last-2yr (per strat x gate)", "```"]
    for strat in ["MOM-TS", "MOM-XS", "TREND"]:
        for gate in GATES:
            s = g[(g["strat"] == strat) & (g["gate"] == gate)].dropna(subset=["first2_total", "oos2_total"])
            if len(s) < 2:
                continue
            top = s.sort_values("first2_total", ascending=False).head(max(len(s) // 2, 1))
            L.append(f"{strat:8s} gate={gate:5s}: top-by-first2 -> held-out median {top['oos2_total'].median():+.1%}, "
                     f"%pos {(top['oos2_total']>0).mean():.0%} (n={len(s)})")
    L += ["```", "", "## Best cells overall (by held-out OOS-2yr)", "```",
          g.sort_values("oos2_total", ascending=False).head(10)[
              ["strat", "lb", "ens", "er_thr", "gate", "full4_total", "first2_total", "oos2_total",
               "oos2_sharpe", "oos2_psr"]].round(3).to_string(index=False), "```"]
    with open(rf"{V1}\reports\summary.md", "w", encoding="utf-8") as fh:
        fh.write("\n".join(L))
    print("\n".join(L), flush=True)


if __name__ == "__main__":
    main()
