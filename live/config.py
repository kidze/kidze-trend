"""kidze-trend LIVE config — fully independent of kidze-td (own repo, state, env, subaccount).

DEPLOYMENT STATUS: BUILT + TESTED, NOT DEPLOYED (owner: revisit when bull regime returns).
DRY_RUN defaults True; real trading additionally requires env keys + explicit confirmations below.
"""
import os

# ---- identity / isolation (anti-conflict guards) ----
STRATEGY_NAME = "kidze-trend-ens20"
ENV_FILE = r"C:\kidze-trend\live\.env"          # its own env, TREND_* vars only — never kidze-td's
ENV_PREFIX = "TREND_"                            # TREND_LIGHTER_KEY etc.
STATE_DIR = r"C:\kidze-trend\live\state"
LOG_DIR = r"C:\kidze-trend\live\logs"
# Real mode refuses to start unless BOTH are set (proves a human configured a DEDICATED subaccount):
#   TREND_SUBACCOUNT_INDEX=<int>  and  TREND_CONFIRM_DEDICATED=YES
# Startup also ABORTS if the subaccount holds any position not in UNIVERSE or deviating from state
# (protects against accidentally pointing at a kidze-td subaccount).

DRY_RUN = True

# ---- universe / data ----
UNIVERSE = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT",
            "BNBUSDT", "AVAXUSDT", "LINKUSDT", "LTCUSDT", "DOTUSDT", "NEARUSDT"]
BINANCE_FAPI = "https://fapi.binance.com"
FETCH_DAYS = 320                                  # >= max(SMA)=200 + buffer; >= max(L)=90
MIN_HIST_D = 180                                  # point-in-time eligibility (parity w/ backtest)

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
DEFAULT_EQUITY_USD = 5000.0                       # dry-run book size (also the recommended deposit)

os.makedirs(STATE_DIR, exist_ok=True)
os.makedirs(LOG_DIR, exist_ok=True)
