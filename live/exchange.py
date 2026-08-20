"""Exchange adapters for kidze-trend live. COMPLETELY independent from kidze-td — no shared
code/state/keys (kidze-td's adapter was READ as an API reference only).

PaperExchange (TREND_MODE=PAPER, the default): a real simulated book, not just an order echo —
positions held in coin qty at average entry price, fills at the engine's reference closes with
PAPER_COST_FRAC charged per side, daily mark-to-market equity, realized/unrealized P&L, every
fill in the ledger. P&L is price+costs only (NO funding — the live funding-parity monitor is
capstone-phase work, docs/ARCHITECTURE.md).

LighterExchange (TREND_MODE=REAL): wired via the async `lighter` SDK bridged to sync on a
background event loop. Refuses to start unless live/.env carries the TREND_LIGHTER_* identity
AND TREND_CONFIRM_DEDICATED=YES (human attestation this is the DEDICATED kidze-trend
subaccount, never shared with kidze-td). Reads fail loud — an empty/malformed account payload
raises, it is NEVER coerced to $0 (lesson inherited from the kidze-td review history).
"""
import math
import os
import threading
import time

import config as CFG
import ledger


def _apply_fill(qty, avg, qty_d, px):
    """Average-cost position update. Returns (new_qty, new_avg, realized_pnl)."""
    if qty == 0.0 or qty * qty_d > 0:            # opening or adding to the same side
        new_qty = qty + qty_d
        new_avg = (abs(qty) * avg + abs(qty_d) * px) / (abs(qty) + abs(qty_d))
        return new_qty, new_avg, 0.0
    closed = min(abs(qty_d), abs(qty))           # reducing, closing, or flipping
    realized = closed * (px - avg) * (1.0 if qty > 0 else -1.0)
    new_qty = qty + qty_d
    if abs(new_qty) < 1e-12:
        return 0.0, 0.0, realized
    if qty * new_qty > 0:                        # partial reduce — avg entry unchanged
        return new_qty, avg, realized
    return new_qty, px, realized                 # flipped through zero — remainder entered at px


class PaperExchange:
    """State layout (state.json): paper = {"cash_usd": float, "positions": {sym: {"qty","avg_px"}}}.
    A bare {"equity_usd": X} state (tests, fresh install) seeds cash_usd=X.
    Equity = cash + unrealized; at the fill instant equity changes by exactly -cost (fills at mark).
    `record=False` (test/replay runs) keeps the real ledger files untouched."""

    def __init__(self, state, record=True):
        self.state = state
        p = state.get("paper")
        if p is None:
            p = {"cash_usd": float(state.get("equity_usd", CFG.DEFAULT_EQUITY_USD)), "positions": {}}
            state["paper"] = p
        self.paper = p
        self.record = record
        self.marks = {}

    def mark_to_market(self, prices):
        """Set today's marks (a pandas Series or dict of sym->close). Every held position MUST
        have a finite mark — a missing mark means bad data, fail loud."""
        self.marks = {s: float(v) for s, v in dict(prices).items()}
        bad = [s for s in self.paper["positions"]
               if not math.isfinite(self.marks.get(s, float("nan")))]
        if bad:
            raise RuntimeError(f"paper MTM: no finite mark for held positions {bad}")
        return {"equity_usd": self.get_equity_usd(), "cash_usd": self.paper["cash_usd"],
                "unrealized_usd": self.unrealized_usd()}

    def unrealized_usd(self):
        return sum(p["qty"] * (self.marks[s] - p["avg_px"])
                   for s, p in self.paper["positions"].items())

    def get_equity_usd(self):
        return float(self.paper["cash_usd"] + self.unrealized_usd())

    def get_positions_usd(self):
        return {s: p["qty"] * self.marks[s] for s, p in self.paper["positions"].items()}

    def positions_detail(self):
        return {s: {"qty": p["qty"], "avg_px": p["avg_px"], "mark": self.marks.get(s),
                    "notional_usd": round(p["qty"] * self.marks[s], 2),
                    "upnl_usd": round(p["qty"] * (self.marks[s] - p["avg_px"]), 2)}
                for s, p in self.paper["positions"].items()}

    def order_delta_usd(self, sym, delta_usd, ref_price):
        px = float(ref_price)
        if not math.isfinite(px) or px <= 0:
            raise RuntimeError(f"paper fill {sym}: bad ref price {ref_price}")
        qty_d = delta_usd / px
        cost = abs(delta_usd) * CFG.PAPER_COST_FRAC
        pos = self.paper["positions"].get(sym, {"qty": 0.0, "avg_px": 0.0})
        new_qty, new_avg, realized = _apply_fill(pos["qty"], pos["avg_px"], qty_d, px)
        if new_qty == 0.0:
            self.paper["positions"].pop(sym, None)
        else:
            self.paper["positions"][sym] = {"qty": new_qty, "avg_px": new_avg}
        self.paper["cash_usd"] += realized - cost
        rec = {"mode": "PAPER", "sym": sym, "delta_usd": round(delta_usd, 2),
               "qty": round(qty_d, 8), "price": px, "cost_usd": round(cost, 4),
               "realized_usd": round(realized, 2)}
        if self.record:
            ledger.append_fill(rec)
        return rec


class LighterExchange:
    """REAL adapter. read_only=True (verify_connection) needs only TREND_LIGHTER_ACCOUNT_INDEX;
    trading additionally needs api key index + private key + TREND_CONFIRM_DEDICATED=YES."""

    VENUE_SYMBOL = {s: s[:-4] for s in CFG.UNIVERSE}     # BTCUSDT -> BTC etc.

    def __init__(self, state=None, read_only=False):
        env = CFG.load_env()
        if not env.get("TREND_LIGHTER_ACCOUNT_INDEX"):
            raise RuntimeError(f"missing TREND_LIGHTER_ACCOUNT_INDEX in {CFG.ENV_FILE} "
                               "(deploy-day checklist step 1-2).")
        if not read_only:
            missing = [k for k in ("TREND_LIGHTER_API_KEY_INDEX", "TREND_LIGHTER_API_PRIVATE_KEY")
                       if not env.get(k)]
            if missing:
                raise RuntimeError(f"REAL mode refused: missing env {missing} in {CFG.ENV_FILE}.")
            if env.get("TREND_CONFIRM_DEDICATED") != "YES":
                raise RuntimeError("REAL mode refused: TREND_CONFIRM_DEDICATED must be YES "
                                   "(human confirmation that this subaccount is DEDICATED to "
                                   "kidze-trend and NOT shared with kidze-td).")
        try:
            import lighter
        except ImportError as e:
            raise RuntimeError("`lighter` SDK not importable for this interpreter.") from e
        self._lighter = lighter
        self.read_only = read_only
        self.account_index = int(env["TREND_LIGHTER_ACCOUNT_INDEX"])
        self.api_key_index = int(env.get("TREND_LIGHTER_API_KEY_INDEX") or 0)
        self._priv = env.get("TREND_LIGHTER_API_PRIVATE_KEY")
        self._loop = __import__("asyncio").new_event_loop()
        self._thr = threading.Thread(target=self._loop.run_forever, daemon=True, name="trend-lighter")
        self._thr.start()
        self._signer = None
        self.markets = {}                                  # venue sym -> metadata
        self._run(self._setup())
        self._load_markets()

    async def _setup(self):
        li = self._lighter
        self._api = li.ApiClient(configuration=li.Configuration(host=CFG.LIGHTER_BASE_URL))
        self._order_api = li.OrderApi(self._api)
        self._acct_api = li.AccountApi(self._api)

    def _run(self, coro):
        import asyncio
        return asyncio.run_coroutine_threadsafe(coro, self._loop).result(timeout=60)

    def _call(self, make_coro, what, retries=5):
        """Retry transient venue/API errors with backoff. One engine run per day, a handful of
        REST calls total — patience over cleverness."""
        last = None
        for i in range(retries):
            try:
                return self._run(make_coro())
            except Exception as e:                         # noqa: BLE001
                last = e
                if i < retries - 1:
                    time.sleep(min(3.0 * (i + 1), 15.0))
        raise RuntimeError(f"{what}: failed after {retries} tries: {str(last)[:200]}")

    def _ob_rows(self, max_age=20.0):
        """order_book_details rows, cached briefly — one fetch serves all 12 symbols (the
        endpoint returns every market), keeping well inside Lighter's ~60 req/min budget."""
        now = time.time()
        cache = getattr(self, "_ob_cache", None)
        if cache is not None and now - cache[0] <= max_age:
            return cache[1]
        obs = self._call(lambda: self._order_api.order_book_details(filter="perp"),
                         what="order_book_details")
        rows = getattr(obs, "order_book_details", None) or []
        self._ob_cache = (time.time(), rows)
        return rows

    def _load_markets(self):
        rows = self._ob_rows()
        want = {v: k for k, v in self.VENUE_SYMBOL.items()}          # BTC -> BTCUSDT
        for r in rows:
            d = r.model_dump()
            if d.get("symbol") in want:
                self.markets[d["symbol"]] = {
                    "market_id": int(d["market_id"]),
                    "size_decimals": int(d["size_decimals"]),
                    "price_decimals": int(d["price_decimals"]),
                    "last": float(d.get("last_trade_price") or 0.0),
                    "min_base": float(d.get("min_base_amount") or 0.0)}
        missing = [v for v in want if v not in self.markets]
        if missing:
            raise RuntimeError(f"Lighter markets missing for {missing} — universe not fully "
                               "listed?! Refusing to trade a partial book.")
        self._id2sym = {m["market_id"]: want[v] for v, m in self.markets.items()}

    def _account(self):
        acc = self._call(lambda: self._acct_api.account(by="index", value=str(self.account_index)),
                         what="account")
        accs = getattr(acc, "accounts", None)
        if not accs:
            raise RuntimeError(f"account read returned no accounts for index {self.account_index} "
                               "(FAILED read — never treated as $0)")
        return accs[0]

    def get_equity_usd(self):
        col = getattr(self._account(), "collateral", None)
        if col is None:
            raise RuntimeError("account payload has no collateral field (malformed response)")
        return float(col)

    def get_positions_usd(self):
        """Signed USD notionals at venue marks. Positions in market_ids OUTSIDE our universe are
        returned under a synthetic UNKNOWN:<id> symbol so the engine's collision guard fires."""
        a = self._account()
        out = {}
        for p in (getattr(a, "positions", None) or []):
            d = p.model_dump()
            sz = float(d.get("position", 0.0) or 0.0)
            if sz == 0.0:
                continue
            qty = sz if int(d.get("sign", 1)) >= 0 else -sz
            mid = int(d.get("market_id", -1))
            sym = self._id2sym.get(mid)
            if sym is None:
                out[f"UNKNOWN:{mid}"] = qty
                continue
            out[sym] = qty * self._mark(sym)
        return out

    def _mark(self, sym):
        v = self.VENUE_SYMBOL[sym]
        for r in self._ob_rows():
            d = r.model_dump()
            if int(d["market_id"]) == self.markets[v]["market_id"]:
                px = float(d.get("last_trade_price") or 0.0)
                if px > 0:
                    self.markets[v]["last"] = px
        px = self.markets[v]["last"]
        if px <= 0:
            raise RuntimeError(f"no venue price for {sym}")
        return px

    def _ensure_signer(self):
        if self._signer is not None:
            return
        if self.read_only:
            raise RuntimeError("read-only adapter cannot sign orders")
        li = self._lighter

        async def mk():
            return li.SignerClient(url=CFG.LIGHTER_BASE_URL, account_index=self.account_index,
                                   api_private_keys={self.api_key_index: self._priv})
        self._signer = self._call(lambda: mk(), what="signer init", retries=4)

    def order_delta_usd(self, sym, delta_usd, ref_price):
        """Market order moving the position by delta_usd (venue-priced). Returns the order record
        (err field set on failure — the engine logs it; self-healing recomputes tomorrow)."""
        v = self.VENUE_SYMBOL[sym]
        m = self.markets[v]
        mark = self._mark(sym)
        qty = delta_usd / mark
        base_units = int(round(abs(qty) * 10 ** m["size_decimals"]))
        rec = {"mode": "REAL", "sym": sym, "delta_usd": round(delta_usd, 2),
               "qty": round(qty, 8), "price": mark, "ref_binance": float(ref_price)}
        min_units = int(round(m["min_base"] * 10 ** m["size_decimals"]))
        if base_units <= 0:
            rec.update(skipped="base_units<=0", err="size rounds to zero contracts")
            ledger.append_fill(rec)
            return rec
        if 0 < base_units < min_units:
            rec.update(skipped="below_min_base",
                       err=f"below venue min_base ({abs(qty):g} < {m['min_base']:g} {v})")
            ledger.append_fill(rec)
            return rec
        is_ask = delta_usd < 0
        lim = mark * (1 - CFG.ORDER_SLIPPAGE) if is_ask else mark * (1 + CFG.ORDER_SLIPPAGE)
        price_units = int(round(lim * 10 ** m["price_decimals"]))
        self._ensure_signer()
        client_id = int(time.time_ns() % (1 << 48))
        tx, resp, err = self._call(lambda: self._signer.create_market_order(
            market_index=m["market_id"], client_order_index=client_id, base_amount=base_units,
            avg_execution_price=price_units, is_ask=is_ask, reduce_only=False),
            what=f"order {sym}")
        if err is None and resp is not None and getattr(resp, "code", 200) != 200:
            err = f"sendTx code={getattr(resp, 'code', '?')} {getattr(resp, 'message', '') or ''}".strip()
        rec.update(sent=True, err=err, client_id=client_id,
                   tx_hash=getattr(resp, "tx_hash", None) if resp else None)
        ledger.append_fill(rec)
        return rec

    def close(self):
        try:
            if self._signer is not None:
                self._run(self._signer.close())
        except Exception:                                  # noqa: BLE001
            pass
        try:
            self._run(self._api.close())
        except Exception:                                  # noqa: BLE001
            pass
        self._loop.call_soon_threadsafe(self._loop.stop)


# Back-compat alias: the pre-2026-08 engine/tests called this DryRunExchange.
DryRunExchange = PaperExchange


def load_state():
    import json
    p = os.path.join(CFG.STATE_DIR, "state.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_state(state):
    import json
    p = os.path.join(CFG.STATE_DIR, "state.json")
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1, sort_keys=True)
    os.replace(tmp, p)   # atomic
