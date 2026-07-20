"""Exchange adapters for kidze-trend live. COMPLETELY independent from kidze-td — no shared code/state/keys.

DryRunExchange: fully functional simulated adapter (positions in the state file, fills at the
provided reference prices). This is what all tests run against, and what a paper phase would use.

LighterExchange: the real adapter SKELETON. Deliberately NOT wired: the dedicated subaccount and
TREND_* keys do not exist yet (owner deploys later). It hard-refuses to start unless
  - env TREND_LIGHTER_KEY / TREND_LIGHTER_SECRET present in live/.env,
  - TREND_SUBACCOUNT_INDEX set, and TREND_CONFIRM_DEDICATED=YES,
  - the `lighter` SDK is importable,
and on startup MUST verify the subaccount holds no positions outside UNIVERSE/state (the
anti-kidze-td-collision guard). Wiring steps are documented in docs/ARCHITECTURE.md (deploy day).
"""
import json
import os

import config as CFG


class DryRunExchange:
    def __init__(self, state):
        self.state = state

    def get_equity_usd(self):
        return float(self.state.get("equity_usd", CFG.DEFAULT_EQUITY_USD))

    def get_positions_usd(self):
        return dict(self.state.get("positions_usd", {}))

    def order_delta_usd(self, sym, delta_usd, ref_price):
        """Simulated fill at ref price. Returns fill record."""
        pos = self.state.setdefault("positions_usd", {})
        pos[sym] = round(pos.get(sym, 0.0) + delta_usd, 2)
        if abs(pos[sym]) < 0.01:
            pos.pop(sym, None)
        return {"sym": sym, "delta_usd": round(delta_usd, 2), "price": ref_price, "mode": "DRY"}


class LighterExchange:
    def __init__(self, state):
        env = _load_env(CFG.ENV_FILE)
        missing = [k for k in ("TREND_LIGHTER_KEY", "TREND_LIGHTER_SECRET",
                               "TREND_SUBACCOUNT_INDEX", "TREND_CONFIRM_DEDICATED") if not env.get(k)]
        if missing:
            raise RuntimeError(f"REAL mode refused: missing env {missing} in {CFG.ENV_FILE}. "
                               "Create the DEDICATED subaccount first (deploy-day checklist).")
        if env["TREND_CONFIRM_DEDICATED"] != "YES":
            raise RuntimeError("REAL mode refused: TREND_CONFIRM_DEDICATED must be YES "
                               "(human confirmation that this subaccount is NOT shared with kidze-td).")
        try:
            import lighter  # noqa: F401
        except ImportError as e:
            raise RuntimeError("REAL mode refused: `lighter` SDK not installed for this interpreter. "
                               "Deploy-day step.") from e
        raise NotImplementedError(
            "LighterExchange wiring is a DEPLOY-DAY task (subaccount does not exist yet): "
            "implement get_equity_usd/get_positions_usd/order_delta_usd via the lighter SDK, "
            "then run tests/test_all.py + the capstone parity checklist in docs/ARCHITECTURE.md.")


def _load_env(path):
    env = {}
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    return env


def load_state():
    p = os.path.join(CFG.STATE_DIR, "state.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_state(state):
    p = os.path.join(CFG.STATE_DIR, "state.json")
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1, sort_keys=True)
    os.replace(tmp, p)   # atomic
