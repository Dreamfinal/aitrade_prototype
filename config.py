"""Runtime config — single source for watchlist, disclaimer, LLM routing, TTL.
Free-first (INV-1): every default endpoint is a local Ollama, never a paid/cloud API.
"""
import os
import pathlib
import re

import yaml

ROOT = pathlib.Path(__file__).parent

# honest invariant (INV-2 / §7.8) — must appear on every output
DISCLAIMER = "ข้อมูลนี้สร้างโดย AI เพื่อการศึกษาเท่านั้น ไม่ใช่คำแนะนำการลงทุน"

# federated Ollama endpoints (Design §5) — local only, no key required
LAPTOP = os.environ.get("OLLAMA_LAPTOP", "http://127.0.0.1:11434")
PC = os.environ.get("OLLAMA_PC", "http://127.0.0.1:11434")

# model -> endpoint map (A/B selector, Design §5). All local => free-first.
MODELS = {
    "qwen2.5:7b": LAPTOP,
    "qwen3:8b": LAPTOP,
    "llama3.1:8b": LAPTOP,
    "scb10x/typhoon2.5-qwen3-4b": PC,
    "scb10x/typhoon2.1-gemma3-12b": LAPTOP,
}
DEFAULT_MODEL = "qwen3:8b"

# short labels for the dashboard A/B selector (DB-4)
MODEL_LABELS = {
    "qwen2.5:7b": "qwen2.5:7b",
    "qwen3:8b": "qwen3:8b",
    "llama3.1:8b": "llama3.1:8b",
    "scb10x/typhoon2.5-qwen3-4b": "typhoon2.5-qwen3-4b",
    "scb10x/typhoon2.1-gemma3-12b": "typhoon2.1-gemma3-12b",
}

# indicator engine A/B selector (parallel to MODELS) — both free local compute.
# plain pandas stays primary (version-proof, TEST_PLAN §0); pandas-ta-classic = oracle.
ENGINES = ["pandas", "pandas-ta-classic"]
DEFAULT_ENGINE = "pandas"
ENGINE_LABELS = {
    "pandas": "pandas (เคี่ยวเอง)",
    "pandas-ta-classic": "pandas-ta-classic (oracle)",
}

CACHE_TTL_MIN = int(os.environ.get("CACHE_TTL_MIN", "30"))
CACHE_DIR = pathlib.Path(os.environ.get("AITRADE_CACHE_DIR", str(ROOT / "output" / "_cache")))
NEWS_CACHE = CACHE_DIR / "news.json"        # P2_GATE §2: one central news cache
SENTIMENT_CACHE = CACHE_DIR / "sentiment.json"  # P2_GATE §7: compute@job -> read@render
DEEPDIVE_CACHE = CACHE_DIR / "deepdive.json"    # P3_GATE §3: compute@job -> read@render (LLM-free)
SIGNAL_STATE = CACHE_DIR / "signal_state.json"  # P5_GATE §1.4: per-coin last-seen for shift diff


# coin -> name aliases for tagging news to watchlist coins (P2_GATE §2 coins[]).
# word-boundary match avoids false positives ("ADA" inside "Canada"); falls back
# to the symbol itself for any watchlist coin not listed here.
COIN_ALIASES = {
    "BTC": ["BTC", "Bitcoin"],
    "ETH": ["ETH", "Ethereum", "Ether"],
    "SOL": ["SOL", "Solana"],
    "XRP": ["XRP", "Ripple"],
    "ADA": ["ADA", "Cardano"],
    "DOGE": ["DOGE", "Dogecoin"],
    "BNB": ["BNB", "Binance Coin", "Binancecoin"],
    "AVAX": ["AVAX", "Avalanche"],
}

_HTML_TAG = re.compile(r"<[^>]+>")


def tag_coins(text, watchlist=None):
    """Watchlist coins mentioned in text (word-boundary, alias-aware)."""
    watchlist = watchlist or WATCHLIST
    found = []
    for coin in watchlist:
        for alias in COIN_ALIASES.get(coin, [coin]):
            if re.search(rf"\b{re.escape(alias)}\b", text or "", re.IGNORECASE):
                found.append(coin)
                break
    return found


def clean_snippet(text, cap=280):
    """Strip raw HTML tags + cap length — short context for the LLM, not a full scrape."""
    return _HTML_TAG.sub("", text or "").strip()[:cap]


def load_watchlist(path=None):
    path = pathlib.Path(path) if path else ROOT / "config" / "watchlist.yml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return list(data["coins"])


WATCHLIST = load_watchlist()


# ── P6 auto-trade limits (P6_GATE §1, owner-locked) ──────────────────────────
# Two tiers: HARD CEILINGS are code-only test-phase maximums (edit only here);
# runtime settings may be tuned via env ONLY to be *stricter*, never looser.
# A looser-than-ceiling or malformed value fails closed at import (see _validate
# below) — a bad limit explodes at startup, never silently during a trade.
# W3 declares these; sizing/guards stay pure (limits injected, never read config).
RISK_PCT_CEILING = 0.01              # 1.0% of balance THB — hard max risk per trade
MAX_POSITION_THB_CEILING = 500       # ฿ per order
DAILY_CAP_THB_CEILING = 1_500        # ฿ spent per day
MAX_TRADES_PER_DAY_CEILING = 3       # orders per day
MIN_STOP_PCT_FLOOR = 0.005           # stop must sit ≥0.5% from entry (floor: stricter = wider)
ALLOW_LIST_CEILING = ("BTC", "ETH")  # a runtime list may only narrow this
CONFIRM_EXPIRY_SEC = 60              # W3: declared only — confirm-step enforcement is W4

# runtime settings (env may tighten, never loosen — validated below)
RISK_PCT = float(os.environ.get("AUTOTRADE_RISK_PCT", "0.005"))                  # default 0.5%
MAX_POSITION_THB = float(os.environ.get("AUTOTRADE_MAX_POSITION_THB", "500"))
DAILY_CAP_THB = float(os.environ.get("AUTOTRADE_DAILY_CAP_THB", "1500"))
MAX_TRADES_PER_DAY = int(os.environ.get("AUTOTRADE_MAX_TRADES_PER_DAY", "3"))
MIN_STOP_PCT = float(os.environ.get("AUTOTRADE_MIN_STOP_PCT", "0.005"))
ALLOW_LIST = tuple(c.strip() for c in os.environ.get("AUTOTRADE_ALLOW_LIST", "BTC,ETH").split(",") if c.strip())

# W4 will read/write these; declared now so the paths are owner-locked in one place.
AUTOTRADE_DAILY_STATE = CACHE_DIR / "autotrade_daily.json"   # per-day spent/count (reset Bangkok midnight)
AUTOTRADE_KILL_FILE = ROOT / "AUTOTRADE_KILL"                # presence (or env AUTOTRADE_KILL=1) halts trading


def _validate_autotrade_limits():
    """Fail-closed (P6_GATE §1): any runtime limit looser than its hard ceiling — or a
    malformed value — raises here at import. The safety net can never be silently widened."""
    errs = []
    if not 0 < RISK_PCT <= RISK_PCT_CEILING:
        errs.append(f"RISK_PCT {RISK_PCT} must be in (0, {RISK_PCT_CEILING}]")
    if not 0 < MAX_POSITION_THB <= MAX_POSITION_THB_CEILING:
        errs.append(f"MAX_POSITION_THB {MAX_POSITION_THB} must be in (0, {MAX_POSITION_THB_CEILING}]")
    if not 0 < DAILY_CAP_THB <= DAILY_CAP_THB_CEILING:
        errs.append(f"DAILY_CAP_THB {DAILY_CAP_THB} must be in (0, {DAILY_CAP_THB_CEILING}]")
    if not 1 <= MAX_TRADES_PER_DAY <= MAX_TRADES_PER_DAY_CEILING:
        errs.append(f"MAX_TRADES_PER_DAY {MAX_TRADES_PER_DAY} must be in [1, {MAX_TRADES_PER_DAY_CEILING}]")
    if MIN_STOP_PCT < MIN_STOP_PCT_FLOOR:           # smaller = looser (stops sit tighter)
        errs.append(f"MIN_STOP_PCT {MIN_STOP_PCT} must be ≥ {MIN_STOP_PCT_FLOOR}")
    outside = set(ALLOW_LIST) - set(ALLOW_LIST_CEILING)
    if outside:
        errs.append(f"ALLOW_LIST {ALLOW_LIST} adds coin(s) outside ceiling {ALLOW_LIST_CEILING}: {outside}")
    untracked = set(ALLOW_LIST_CEILING) - set(WATCHLIST)
    if untracked:
        errs.append(f"ALLOW_LIST_CEILING {ALLOW_LIST_CEILING} not in watchlist: {untracked}")
    if errs:
        raise ValueError("autotrade limits fail-closed: " + "; ".join(errs))


_validate_autotrade_limits()


def autotrade_limits():
    """The one validated limits dict (incl. risk_pct) callers inject into the pure
    modules — sizing.build_intent / guards.check never read config themselves (INV-11)."""
    return {
        "risk_pct": RISK_PCT,
        "max_position_thb": MAX_POSITION_THB,
        "daily_cap_thb": DAILY_CAP_THB,
        "max_trades_per_day": MAX_TRADES_PER_DAY,
        "allow_list": list(ALLOW_LIST),
        "min_stop_pct": MIN_STOP_PCT,
    }


def is_paid_endpoint(url):
    """Free-first guard: cloud/paid hosts a worker must never hit by default."""
    paid = ("openai.com", "anthropic.com", "googleapis.com", "api.openai", "api.anthropic")
    return any(p in url for p in paid)
