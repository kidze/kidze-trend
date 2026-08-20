"""Refresh data/raw for the DEPLOYED 12-major universe (full re-download, listing -> now).
Reuses download_wide's fetchers verbatim so schema/files stay identical for v1-v5 + the live
test battery. Run: python scripts/update_data.py"""
import sys
import time

import pandas as pd

sys.path.insert(0, r"C:\kidze-trend\scripts")
sys.path.insert(0, r"C:\kidze-trend\live")
from download_wide import OUT, FAPI, get, ms, klines_1h   # noqa: E402
import config as CFG                                       # noqa: E402


def funding_full(sym, start_ms):
    """FULL funding history. download_wide.funding() paginated from startTime=0, but Binance's
    fundingRate endpoint IGNORES startTime=0 and returns only the LATEST 500 rows — so every
    _funding.parquet before 2026-08-21 covered only ~5.5 months (v1-v4 sims undercharged funding
    on older history). Fix: page forward from the symbol's first kline timestamp."""
    rows, cur = [], int(start_ms)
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
    return (df[["fundingTime", "fundingRate"]]
            .drop_duplicates("fundingTime").sort_values("fundingTime"))


def main():
    t0 = time.time()
    for i, s in enumerate(CFG.UNIVERSE, 1):
        kl = klines_1h(s)
        kl.to_parquet(rf"{OUT}\{s}_1h.parquet", index=False)
        fu = funding_full(s, kl.open_time.min())
        fu.to_parquet(rf"{OUT}\{s}_funding.parquet", index=False)
        print(f"[{i}/{len(CFG.UNIVERSE)}] {s}: 1h {len(kl)} rows "
              f"({pd.Timestamp(kl.open_time.min(), unit='ms').date()} -> "
              f"{pd.Timestamp(kl.open_time.max(), unit='ms').date()}), "
              f"funding {len(fu)} ({time.time() - t0:.0f}s)", flush=True)
    print(f"done {(time.time() - t0) / 60:.1f} min", flush=True)


if __name__ == "__main__":
    main()
