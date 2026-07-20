"""kidze-trend v4 — 10-random-start consistency test (see v4/SPEC.md)."""
import numpy as np
import pandas as pd
from scipy.stats import norm, skew, kurtosis
import sys

sys.path.insert(0, r"C:\kidze-trend\scripts")
from validate_v3 import load, xs_weights, cell_ret, UNIVERSE, LOOKBACKS, NLEGS, SMAS  # noqa: E402

V4 = r"C:\kidze-trend\v4"
N_STARTS = 10
SEED = 42


def stats_slice(r):
    r = pd.to_numeric(r, errors="coerce").dropna().astype(float)
    if len(r) < 200 or r.abs().sum() == 0:
        return None
    eq = (1 + r).cumprod()
    yrs = (r.index[-1] - r.index[0]).days / 365.25
    cagr = eq.iloc[-1] ** (1 / yrs) - 1 if eq.iloc[-1] > 0 else -1.0
    dd = (eq / eq.cummax() - 1).min()
    sh = r.mean() / r.std() * np.sqrt(365.25) if r.std() > 0 else np.nan
    return dict(cagr=cagr, maxdd=dd, sharpe=sh, calmar=(cagr / abs(dd)) if dd < 0 else np.nan)


def main():
    C, Cff, CUM = load()
    end = C.index.max()
    rng = np.random.default_rng(SEED)
    offsets = np.sort(rng.choice(np.arange(720, 2400), size=N_STARTS, replace=False))[::-1]  # >=2yr of trading per start
    starts = [(end - pd.Timedelta(days=int(o))).normalize() for o in offsets]
    print("starts:", ", ".join(s.strftime("%Y-%m-%d") for s in starts), flush=True)

    btc = Cff["BTCUSDT"]
    gates = {}
    for sma in SMAS:
        mm = (btc / btc.rolling(sma, min_periods=sma).mean()).shift(1)
        gates[sma] = pd.Series(np.where(np.isfinite(mm), (mm >= 1.0).astype(float), 0.0), index=C.index)
    Wc = {(L, n): xs_weights(C, Cff, L, n) for L in LOOKBACKS for n in NLEGS}
    print(f"weights {len(Wc)}, gates {len(gates)}", flush=True)

    rows = {}
    for (L, n), W in Wc.items():
        for sma in SMAS:
            r = cell_ret(W, gates[sma], Cff, CUM)
            per = []
            for s0 in starts:
                st = stats_slice(r[r.index >= s0])
                if st:
                    per.append(st)
            if len(per) < N_STARTS:
                continue
            cag = np.array([p["cagr"] for p in per])
            dds = np.array([p["maxdd"] for p in per])
            cal = np.array([p["calmar"] for p in per])
            shs = np.array([p["sharpe"] for p in per])
            rows[(L, n, sma)] = dict(
                L=L, n=n, sma=sma,
                cagr_floor=cag.min(), cagr_med=np.median(cag), cagr_max=cag.max(),
                dd_worst=dds.min(), calmar_med=np.median(cal), sharpe_med=np.median(shs),
                n_pos=int((cag > 0).sum()),
                g1_all=bool(dds.min() >= -0.35))
    g = pd.DataFrame(rows.values())
    g.to_csv(rf"{V4}\reports\grid_multistart.csv", index=False)

    elig = g[(g["n_pos"] == N_STARTS) & g["g1_all"]]
    top = elig.sort_values(["cagr_floor", "calmar_med"], ascending=False).head(20).copy()

    # 1-day-lag stress on the top 20 (median CAGR across starts, lagged)
    lag_med = []
    for _, r_ in top.iterrows():
        key = (int(r_["L"]), int(r_["n"]))
        rl = cell_ret(Wc[key], gates[int(r_["sma"])], Cff, CUM, lag=1)
        lc = [stats_slice(rl[rl.index >= s0]) for s0 in starts]
        lc = [x["cagr"] for x in lc if x]
        lag_med.append(np.median(lc) if lc else np.nan)
    top["lag1_cagr_med"] = lag_med

    lines = [f"# kidze-trend v4 — 10-random-start consistency (seed {SEED})", "",
             "starts: " + ", ".join(s.strftime("%Y-%m-%d") for s in starts), "",
             f"cells evaluated on all {N_STARTS} starts: {len(g)}/315",
             f"cells positive on ALL starts: {(g['n_pos']==N_STARTS).mean():.0%} | "
             f"ALL-start G1 (worst DD<=35%): {(g['g1_all']).mean():.0%} | both: {len(elig)}", "",
             "## TOP 20 (10/10 positive + worst-DD<=35%, ranked by FLOOR CAGR then median Calmar)", "```",
             top[["L", "n", "sma", "cagr_floor", "cagr_med", "cagr_max", "dd_worst",
                  "calmar_med", "sharpe_med", "lag1_cagr_med"]].round(3).to_string(index=False),
             "```"]
    with open(rf"{V4}\reports\summary.md", "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    print("\n".join(lines), flush=True)


if __name__ == "__main__":
    main()
