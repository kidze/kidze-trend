"""kidze-trend LIVE config — fully independent of kidze-td (own repo, state, env, subaccount).

MODE comes from live/.env (TREND_MODE): PAPER (default — shadow book, simulated fills,
mark-to-market P&L, no keys needed) or REAL (Lighter orders; requires keys + confirmations).
Deployment status 2026-08-21: PAPER shadow running; REAL awaits owner go + funded subaccount.
"""
import os

# ---- identity / isolation (anti-conflict guards) ----
STRATEGY_NAME = "kidze-trend-ens20"
ENV_FILE = r"C:\kidze-trend\live\.env"          # its own env, TREND_* vars only — never kidze-td's
STATE_DIR = r"C:\kidze-trend\live\state"
LOG_DIR = r"C:\kidze-trend\live\logs"
# Real mode refuses to start unless the .env proves a human configured a DEDICATED subaccount:
#   TREND_LIGHTER_ACCOUNT_INDEX / TREND_LIGHTER_API_KEY_INDEX / TREND_LIGHTER_API_PRIVATE_KEY
#   and TREND_CONFIRM_DEDICATED=YES.
# Startup also ABORTS if the subaccount holds any position outside UNIVERSE
# (protects against accidentally pointing at a kidze-td subaccount).


def load_env(path=None):
    """Parse live/.env (KEY=VALUE lines, # comments). The engine reads ONLY this file — never
    OS-scope env vars — so the trading identity is exactly what sits next to the code."""
    env = {}
    p = path or ENV_FILE
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    return env


_ENV = load_env()
MODE = _ENV.get("TREND_MODE", "PAPER").upper()   # PAPER | REAL
if MODE not in ("PAPER", "REAL"):
    raise RuntimeError(f"TREND_MODE must be PAPER or REAL, got {MODE!r}")

# ---- universe / data ----
UNIVERSE = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT",
            "BNBUSDT", "AVAXUSDT", "LINKUSDT", "LTCUSDT", "DOTUSDT", "NEARUSDT"]
BINANCE_FAPI = "https://fapi.binance.com"
FETCH_DAYS = 320                                  # >= max(SMA)=200 + buffer; >= max(L)=90
MIN_HIST_D = 180                                  # point-in-time eligibility (parity w/ backtest)
FETCH_RETRIES = 5                                 # network retries (exp backoff) per fetch
CANDLE_WAIT_RETRIES = 5                           # extra retries when today's candle isn't out yet
CANDLE_WAIT_S = 60

# ---- the ensemble: TOP-20 warriors from v4 (L, n, SMA), equal-weighted ----
TOP20 = [(14, 2, 100), (14, 2, 50), (14, 2, 75), (14, 2, 120), (90, 2, 200),
         (60, 3, 200), (28, 3, 120), (90, 2, 175), (60, 3, 120), (90, 3, 75),
         (90, 3, 200), (28, 3, 100), (21, 6, 120), (28, 3, 50), (50, 2, 120),
         (90, 3, 120), (21, 5, 120), (28, 3, 75), (60, 2, 120), (90, 3, 175)]

# ---- execution ----
MIN_ORDER_USD = 10.0                              # Lighter min_quote (observed 2026-07-20)
REBAL_TOL_FRAC = 0.004                            # skip deltas < 0.4% of equity (noise/cost control)
MAX_GROSS = 1.05                                  # sanity ceiling (book is designed gross<=1.0)
MAX_SINGLE_W = 0.30                               # no single coin above 30% (ens max possible 0.25)
MAX_DAILY_MOVE = 0.60                             # abort if any coin "moved" >60% (bad-data guard;
#                                                   real alt days reach ~40%: NEAR +38.8% on 2024-03-05)
DEFAULT_EQUITY_USD = 5000.0                       # paper book start (also the recommended deposit)
PAPER_COST_FRAC = 0.0010                          # paper fill cost: 10 bps per side (backtest parity)
#                                                   NOTE: paper P&L is price+costs only, NO funding —
#                                                   live funding parity is a capstone-phase monitor.
ORDER_SLIPPAGE = 0.01                             # REAL market orders: max 1% through venue last px

# ---- Lighter (REAL mode only) ----
LIGHTER_BASE_URL = _ENV.get("TREND_LIGHTER_BASE_URL", "https://mainnet.zklighter.elliot.ai")

# ---- dashboard ----
DASH_PORT = 8788                                  # kidze-td owns :8787 — NEVER reuse it

os.makedirs(STATE_DIR, exist_ok=True)
os.makedirs(LOG_DIR, exist_ok=True)
