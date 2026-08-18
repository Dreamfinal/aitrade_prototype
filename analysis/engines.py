"""engines.py — map an engine key to its summarize fn (the A/B 'indicator engine' seam).

Lives in analysis/ (not config) because it imports the indicator modules, and config
must stay free of analysis imports (circular). server resolves the request key here.
"""
from config import DEFAULT_ENGINE
from analysis import indicators, indicators_ta

ENGINE_FNS = {
    "pandas": indicators.summarize,
    "pandas-ta-classic": indicators_ta.summarize,
}


def resolve_key(engine=None):
    """Canonical engine key actually used — unknown/None -> default (so the result can
    echo what really ran; ET-4 fallback). Pairs with resolve(): ENGINE_FNS[resolve_key(k)] is resolve(k)."""
    return engine if engine in ENGINE_FNS else DEFAULT_ENGINE


def resolve(engine=None):
    """engine key -> summarize fn; unknown/None falls back to the default (plain pandas)."""
    return ENGINE_FNS[resolve_key(engine)]
