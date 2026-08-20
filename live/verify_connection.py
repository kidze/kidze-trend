"""Deploy-day READ-ONLY Lighter check (no orders, no signing, no state changes).
Run AFTER filling TREND_LIGHTER_ACCOUNT_INDEX in live/.env:
    python live/verify_connection.py
Prints equity, positions, and per-market metadata for the 12-coin universe, and runs the
collision pre-check (any non-universe position = the WRONG subaccount)."""
import sys

sys.path.insert(0, r"C:\kidze-trend\live")
import config as CFG                    # noqa: E402
from exchange import LighterExchange    # noqa: E402


def main():
    print(f"connecting to {CFG.LIGHTER_BASE_URL} (read-only) ...", flush=True)
    ex = LighterExchange(read_only=True)
    try:
        print(f"account_index : {ex.account_index}")
        eq = ex.get_equity_usd()
        print(f"equity (USDC) : ${eq:,.2f}")
        pos = ex.get_positions_usd()
        if pos:
            print("positions     :")
            for s, v in sorted(pos.items()):
                print(f"   {s:<14} {v:+,.2f}")
        else:
            print("positions     : (none)")
        unknown = [s for s in pos if s not in CFG.UNIVERSE]
        if unknown:
            print(f"\n### COLLISION PRE-CHECK FAILED: non-universe positions {unknown}")
            print("### This is NOT a dedicated kidze-trend subaccount. Do NOT proceed.")
            return 2
        print("\nmarkets (12/12 required):")
        for sym in CFG.UNIVERSE:
            m = ex.markets[ex.VENUE_SYMBOL[sym]]
            print(f"   {sym:<10} id={m['market_id']:<4} size_dec={m['size_decimals']} "
                  f"price_dec={m['price_decimals']} min_base={m['min_base']:g} "
                  f"last=${m['last']:,.4f}")
        floor_ok = eq >= 2500
        print(f"\ndeposit check : ${eq:,.2f} vs hard floor $2,500 -> "
              f"{'OK' if floor_ok else 'BELOW FLOOR — fund before go-live'}")
        print("verify_connection: ALL READS OK")
        return 0
    finally:
        ex.close()


if __name__ == "__main__":
    raise SystemExit(main())
