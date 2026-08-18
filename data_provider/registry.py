"""Market -> provider registry (MT5 pivot spec §1). One get_provider(market) is the single
seam analyze.py/server.py route through, so the rest of the app never imports a concrete provider.

crypto stays fully decoupled from MT5: the MT5Provider (and its `import MetaTrader5`) is built
lazily on the first forex/metals/indices request, so the crypto path — and the crypto test suite —
keep working even if the MT5 package/terminal is absent.
"""
from data_provider.bitkub import BitkubProvider

_BITKUB = BitkubProvider()
_MT5 = None                       # built on first non-crypto request (lazy MT5 import)
_MT5_MARKETS = ("forex", "metals", "indices")


def _mt5():
    global _MT5
    if _MT5 is None:
        from data_provider.mt5_provider import MT5Provider   # lazy: keep MetaTrader5 off the crypto path
        _MT5 = MT5Provider()
    return _MT5


def get_provider(market):
    """crypto -> BitkubProvider; forex/metals/indices -> MT5Provider. Unknown -> ValueError
    (fail-loud at the boundary, never a silent wrong-market fetch)."""
    if market == "crypto":
        return _BITKUB
    if market in _MT5_MARKETS:
        return _mt5()
    raise ValueError(f"unknown market {market!r}; known: crypto, {', '.join(_MT5_MARKETS)}")
