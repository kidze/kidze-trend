"""Verify the ONE promising result: cross-sectional momentum + BTC>SMA200 bull gate.
Same rigor that killed the others: cost curve, SMA-window robustness, n-legs robustness,
yearly stability (one-lucky-stretch check), and a BETA check (corr to basket -- is it really
market-neutral, or did the gate sneak beta back in?)."""
import sys
import numpy as np
import pandas as pd

sys.path.insert(0, r"C:\kidze-trend\scripts")
from backtest_trend import (load_daily, mom_weights, stats, UNIVERSE, TIER,  # noqa: E402
                            START, SPLIT, TARGET_VOL)

px = load_daily()
btc = px["BTCUSDT"]
ewb_ret = px.pct_change().mean(axis=1)   # equal-weight basket daily return (market proxy)


def bull_gate(win):
    return (btc > btc.rolling(win, min_periods=win // 2).mean()).shift(1)


def sim(px, lb, n, gate, cost_bps=None):
    W = mom_weights(px, lb, "XS", n=n)
    g = gate.reindex(W.index).fillna(False).to_numpy()
    Wg = W * g[:, None]
    ret = px.pct_change().shift(-1)
    gross = (Wg * ret).sum(axis=1)
    tier = (np.full(12, cost_bps) / 1e4) if cost_bps is not None else TIER
    cost = (Wg.diff().abs() * tier * 2).sum(axis=1)
    r = (gross - cost)
    rv = r.rolling(20, min_periods=10).std().shift(1) * np.sqrt(365.25)
    scale = (TARGET_VOL / rv).clip(upper=3.0).fillna(1.0)
    return (r * scale)


def w(r, a, b=None):
    x = r[r.index >= a]
    if b is not None:
        x = x[x.index < b]
    return stats(x)


print("=== 1. COST sensitivity (MOM-XS lb60 n3, bull SMA200; held-out OOS-2yr) ===")
gate = bull_gate(200)
for bps in [0, 3, 5, 10, 20]:
    r = sim(px, 60, 3, gate, cost_bps=bps)
    s = w(r, SPLIT)
    print(f"  {bps:2d}bps/side: OOS-2yr {s['total']:+.1%} (CAGR {s['cagr']:+.1%}, Sharpe {s['sharpe']:.2f}, PSR {s['psr']:.2f})")
r_tier = sim(px, 60, 3, gate)
print(f"  tiered   : OOS-2yr {w(r_tier,SPLIT)['total']:+.1%}")

print("\n=== 2. SMA-window robustness (is 200 cherry-picked? tiered cost, lb60 n3) ===")
for win in [100, 150, 200, 250, 300]:
    r = sim(px, 60, 3, bull_gate(win))
    f2, o2 = w(r, START, SPLIT), w(r, SPLIT)
    print(f"  SMA{win}: first2 {f2['total']:+.0%}  held-out {o2['total']:+.0%}  (Sharpe {o2['sharpe']:.2f})")

print("\n=== 3. lookback x n-legs robustness (bull SMA200, tiered, held-out OOS-2yr) ===")
for lb in [14, 30, 60, 90]:
    line = f"  lb{lb:3d}: "
    for n in [2, 3, 4]:
        r = sim(px, lb, n, gate)
        line += f"n{n}={w(r,SPLIT)['total']:+.0%} "
    print(line)

print("\n=== 4. yearly stability (one-lucky-stretch check; lb60 n3 bull200 tiered) ===")
r = sim(px, 60, 3, gate)
yr = (1 + r[r.index >= START]).groupby((r[r.index >= START]).index.year).prod() - 1
print("  " + "  ".join(f"{y}:{v:+.0%}" for y, v in yr.items()))
eq = (1 + r[r.index >= START]).cumprod()
mo = eq.resample("1ME").last().pct_change().dropna()
print(f"  monthly: %positive {(mo>0).mean():.0%}, worst {mo.min():+.1%}, best {mo.max():+.1%}, "
      f"maxDD {(eq/eq.cummax()-1).min():+.1%}")

print("\n=== 5. BETA check: is it market-neutral, or beta via the gate? (corr to EW basket) ===")
rr = r[r.index >= START]
common = rr.index.intersection(ewb_ret.index)
c = np.corrcoef(rr.reindex(common).fillna(0), ewb_ret.reindex(common).fillna(0))[0, 1]
netexp = (mom_weights(px, 60, 3 if False else 3, "XS") * bull_gate(200).reindex(px.index).fillna(False).to_numpy()[:, None]).sum(axis=1)
print(f"  corr(strategy, EW-basket) = {c:+.3f}  (near 0 = market-neutral alpha; high = hidden beta)")
print(f"  mean net $ exposure (should be ~0): {netexp[netexp.index>=START].mean():+.4f}")
print(f"  strategy OOS-2yr {w(r,SPLIT)['total']:+.1%}  vs  EW-basket OOS-2yr "
      f"{(px[px.index>=SPLIT].mean(axis=1).iloc[-1]/px[px.index>=SPLIT].mean(axis=1).iloc[0]-1):+.1%}")
