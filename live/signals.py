"""Signal math for kidze-trend live — EXACT parity with the validated backtest (validate_v3).

Single code path operating on a daily-closes DataFrame (dates x symbols, raw, may contain NaN
pre-listing / outage gaps). The backtest semantics replicated exactly:
  - Cff = ffill(closes); trailing return r_L = Cff/Cff.shift(L) - 1
  - eligibility: Cff & Cff.shift(L) non-NaN, and >=MIN_HIST_D days since first valid close
  - cell weights: long top-n (+0.5/n), short bottom-n (-0.5/n); flat if <2n eligible
  - gate: MM = BTC/SMA(sma, min_periods=sma) SHIFTED 1 day; ON iff MM >= 1.0
  - ensemble = mean of the 20 gated cell vectors
"""
import urllib.request
import json
import time
import numpy as np
import pandas as pd

import config as CFG


def fetch_daily_closes(days=None):
    """Fetch CLOSED daily candles from Binance for the universe. Returns (df, last_closed_date)."""
    days = days or CFG.FETCH_DAYS
    out = {}
    now_ms = int(time.time() * 1000)
    for sym in CFG.UNIVERSE:
        url = (f"{CFG.BINANCE_FAPI}/fapi/v1/klines?symbol={sym}&interval=1d&limit={days + 2}")
        req = urllib.request.Request(url, headers={"User-Agent": f"{CFG.STRATEGY_NAME}/1.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            k = json.loads(r.read().decode())
        rows = [(int(x[0]), float(x[4])) for x in k if int(x[6]) <= now_ms]  # CLOSED candles only
        s = pd.Series({pd.Timestamp(t, unit="ms", tz="UTC").normalize(): c for t, c in rows})
        out[sym] = s[~s.index.duplicated()]
        time.sleep(0.08)
    df = pd.DataFrame(out).sort_index()
    return df, df.index[-1]


def cell_weights_last(Cff, first_valid, L, n, asof_i):
    """Weights for ONE cell at row index asof_i (exact backtest ranking semantics)."""
    if asof_i - L < 0:
        return {}
    row_now = Cff.iloc[asof_i]
    row_lag = Cff.iloc[asof_i - L]
    elig = {}
    for s in Cff.columns:
        fv = first_valid.get(s)
        if fv is None or (Cff.index[asof_i] - fv).days < CFG.MIN_HIST_D:
            continue
        if np.isfinite(row_now[s]) and np.isfinite(row_lag[s]):
            elig[s] = row_now[s] / row_lag[s] - 1.0
    if len(elig) < 2 * n:
        return {}
    ranked = sorted(elig, key=elig.get)
    w = {}
    for s in ranked[-n:]:
        w[s] = 0.5 / n
    for s in ranked[:n]:
        w[s] = -0.5 / n
    return w


def gate_on(Cff, sma, asof_i):
    """Hard gate at MM>=1.0 using YESTERDAY's close vs SMA (backtest shift(1) parity)."""
    j = asof_i - 1
    if j - sma + 1 < 0:
        return False
    btc = Cff["BTCUSDT"].iloc[j - sma + 1: j + 1]
    if btc.isna().any() or len(btc) < sma:
        return False
    mm = Cff["BTCUSDT"].iloc[j] / btc.mean()
    return bool(np.isfinite(mm) and mm >= 1.0)


def ensemble_targets(closes, asof=None, cells=None):
    """Ensemble target weights (dict sym->weight) + diagnostics, as of `asof` (default last row)."""
    cells = cells or CFG.TOP20
    Cff = closes.ffill()
    first_valid = {s: closes[s].first_valid_index() for s in closes.columns}
    asof_i = len(Cff) - 1 if asof is None else Cff.index.get_loc(asof)
    agg = {s: 0.0 for s in closes.columns}
    n_on = 0
    for (L, n, sma) in cells:
        if not gate_on(Cff, sma, asof_i):
            continue
        w = cell_weights_last(Cff, first_valid, L, n, asof_i)
        if not w:
            continue
        n_on += 1
        for s, v in w.items():
            agg[s] += v
    k = len(cells)
    tgt = {s: v / k for s, v in agg.items() if abs(v) > 1e-12}
    gross = sum(abs(v) for v in tgt.values())
    return tgt, {"date": str(Cff.index[asof_i].date()), "cells_on": n_on, "cells_total": k,
                 "gross": round(gross, 4), "n_positions": len(tgt)}


def gate_detail(closes, cells=None):
    """Per-SMA-window gate reading at the last row (same shift-1 math as gate_on) — for
    state/dashboard display. Returns {sma: {"mm": float|None, "on": bool, "cells": int}}."""
    cells = cells or CFG.TOP20
    Cff = closes.ffill()
    asof_i = len(Cff) - 1
    counts = {}
    for (_, _, sma) in cells:
        counts[sma] = counts.get(sma, 0) + 1
    out = {}
    for sma in sorted(counts):
        j = asof_i - 1
        if j - sma + 1 < 0:
            out[sma] = {"mm": None, "on": False, "cells": counts[sma]}
            continue
        btc = Cff["BTCUSDT"].iloc[j - sma + 1: j + 1]
        if btc.isna().any() or len(btc) < sma:
            out[sma] = {"mm": None, "on": False, "cells": counts[sma]}
            continue
        mm = float(Cff["BTCUSDT"].iloc[j] / btc.mean())
        out[sma] = {"mm": round(mm, 4), "on": bool(np.isfinite(mm) and mm >= 1.0),
                    "cells": counts[sma]}
    return out
