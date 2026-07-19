"""Download 1h klines + funding for a WIDER universe (validation of kidze-trend).
All Lighter-listed + Binance-perp, auto-detect listing (startTime=0)."""
import time
import json
import urllib.request
import pandas as pd

OUT = r"C:\kidze-trend\data\raw"
FAPI = "https://fapi.binance.com"
UA = {"User-Agent": "kidze-trend-dl/1.0"}
# 24 liquid perps on Lighter with Binance-perp history (majors + midcaps for cross-sectional breadth)
UNIVERSE = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT", "BNBUSDT", "AVAXUSDT",
            "LINKUSDT", "LTCUSDT", "DOTUSDT", "NEARUSDT", "BCHUSDT", "XLMUSDT", "TRXUSDT", "UNIUSDT",
            "FILUSDT", "ICPUSDT", "AAVEUSDT", "APTUSDT", "ARBUSDT", "OPUSDT", "SUIUSDT", "SEIUSDT"]
KCOLS = ["open_time", "open", "high", "low", "close", "volume", "close_time",
         "quote_volume", "count", "tbbv", "tbqv", "ignore"]


def get(url, tries=5):
    for a in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return json.loads(r.read().decode())
        except Exception:
            if a == tries - 1:
                raise
            time.sleep(2 ** a)


def ms(v):
    v = int(v)
    return v // 1000 if v > 10 ** 14 else v


def klines_1h(sym):
    out, cur = [], 0
    while True:
        d = get(f"{FAPI}/fapi/v1/klines?symbol={sym}&interval=1h&startTime={cur}&limit=1500")
        if not d:
            break
        out.extend(d)
        nxt = ms(d[-1][0]) + 1
        if nxt <= cur:
            break
        cur = nxt
        if len(d) < 1500:
            break
        time.sleep(0.08)
    df = pd.DataFrame(out, columns=KCOLS)
    for c in ["open", "high", "low", "close", "quote_volume"]:
        df[c] = pd.to_numeric(df[c])
    df["open_time"] = df["open_time"].map(ms).astype("int64")
    return df[["open_time", "open", "high", "low", "close", "quote_volume"]].drop_duplicates("open_time").sort_values("open_time")


def funding(sym):
    rows, cur = [], 0
    while True:
        d = get(f"{FAPI}/fapi/v1/fundingRate?symbol={sym}&startTime={cur}&limit=1000")
        if not d:
            break
        rows.extend(d)
        nxt = ms(d[-1]["fundingTime"]) + 1
        if nxt <= cur:
            break
        cur = nxt
        if len(d) < 1000:
            break
        time.sleep(0.1)
    df = pd.DataFrame(rows)
    df["fundingTime"] = df["fundingTime"].map(ms).astype("int64")
    df["fundingRate"] = pd.to_numeric(df["fundingRate"])
    return df[["fundingTime", "fundingRate"]].drop_duplicates("fundingTime").sort_values("fundingTime")


def main():
    t0 = time.time()
    for i, s in enumerate(UNIVERSE, 1):
        kl = klines_1h(s)
        kl.to_parquet(rf"{OUT}\{s}_1h.parquet", index=False)
        fu = funding(s)
        fu.to_parquet(rf"{OUT}\{s}_funding.parquet", index=False)
        print(f"[{i}/{len(UNIVERSE)}] {s}: 1h {len(kl)} (from {pd.Timestamp(kl.open_time.min(),unit='ms').date()}), "
              f"funding {len(fu)} ({time.time()-t0:.0f}s)", flush=True)
    print(f"done {(time.time()-t0)/60:.1f} min", flush=True)


if __name__ == "__main__":
    main()
