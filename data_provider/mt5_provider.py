"""MT5Provider — forex/metals/indices OHLCV via MetaTrader 5, shaped exactly like bitkub
(open/high/low/close/volume + DatetimeIndex) so analysis/ reuses 0 lines (MT5 pivot spec §1).

Windows-only + needs the MT5 terminal running. The terminal connection is LAZY: importing this
module never touches MT5 (spec boundary — `import data_provider.mt5_provider` must work headless,
and tests must not hit a live terminal). connect() is only reached on the first real fetch.

MT5 module = one connection per process -> any route touching MT5 must stay single-worker
(or serialise behind a lock). Account credentials come from .env; the recommended mode is
path-only (owner stays logged into the terminal, Python never holds the password).
"""
import os
import pathlib

import pandas as pd
import yaml

import MetaTrader5 as mt5

_SYMBOLS_PATH = pathlib.Path(__file__).parent.parent / "config" / "symbols.yml"

# resolution -> MT5 timeframe. Keys mirror the Bitkub allowlist so the dashboard tf selector
# routes either provider unchanged. Unknown -> daily (matches bitkub's default-to-1D leniency).
_TF = {
    "1": mt5.TIMEFRAME_M1, "5": mt5.TIMEFRAME_M5, "15": mt5.TIMEFRAME_M15,
    "60": mt5.TIMEFRAME_H1, "240": mt5.TIMEFRAME_H4, "1D": mt5.TIMEFRAME_D1,
}

# T1 verified: Exness server runs UTC+0, so the default is 0. Kept as a knob because other
# brokers run UTC+2/+3 (+DST) — a real server's clock is not the ideal on paper; leave the dial.
MT5_TIMEZONE_OFFSET = int(os.environ.get("MT5_TIMEZONE_OFFSET", "0"))


class MT5ConnectionError(RuntimeError):
    """Terminal not reachable — surfaced loud so a dead pipeline never looks like 'no data'."""


def _load_aliases():
    """Flatten symbols.yml -> one {name: broker_symbol} map (+ identity for every watchlist symbol).
    Cached on the function attribute so the YAML is read once."""
    if getattr(_load_aliases, "_cache", None) is None:
        data = yaml.safe_load(_SYMBOLS_PATH.read_text(encoding="utf-8")) or {}
        flat = {}
        for market in data.values():
            for sym in (market.get("watchlist") or []):
                flat[sym] = sym                       # identity: a real broker symbol resolves to itself
            flat.update(market.get("aliases") or {})  # friendly/canonical name -> broker symbol
        _load_aliases._cache = flat
    return _load_aliases._cache


def resolve_symbol(name):
    """Friendly/canonical name (XAUUSD, GOLD) -> broker symbol (XAUUSDm). Unknown -> unchanged
    (symbol_select then decides; risk #3 fallback to symbols_get pattern-match is a later refinement)."""
    return _load_aliases().get(name, _load_aliases().get(name.upper(), name))


def connect(path=None, login=None, password=None, server=None, timeout=60000):
    """Initialise the MT5 terminal link. Env-driven; path-only is the recommended/safe mode."""
    path = path or os.environ.get("MT5_TERMINAL_PATH") or None
    login = login or os.environ.get("MT5_LOGIN")
    password = password or os.environ.get("MT5_PASSWORD")
    server = server or os.environ.get("MT5_SERVER")
    kwargs = {"timeout": timeout}
    if path:
        kwargs["path"] = path
    if login:                                          # only pass creds if the owner set them
        kwargs.update(login=int(login), password=password, server=server)
    if not mt5.initialize(**kwargs):
        raise MT5ConnectionError(f"initialize failed: {mt5.last_error()}")
    info = mt5.terminal_info()
    if info is None or not info.connected:
        raise MT5ConnectionError("terminal not connected to broker")
    return True


def ensure_connected():
    """Guard in front of every MT5 call — the terminal can drop mid-run (spec risk #1)."""
    info = mt5.terminal_info()
    if info is None or not info.connected:
        connect()


class MT5Provider:
    """MarketProvider for forex/metals/indices. One instance serves all three (MT5 = one
    connection/process); the registry routes markets to it."""
    market = "mt5"

    def fetch_ohlcv(self, symbol, resolution="1D", count=300):
        """Last `count` bars as a bitkub-shaped DataFrame, or None if unavailable (mirrors
        bitkub's honest-None contract — never raises on a missing pair)."""
        ensure_connected()
        sym = resolve_symbol(symbol)
        if not mt5.symbol_select(sym, True):
            return None
        rates = mt5.copy_rates_from_pos(sym, _TF.get(resolution, mt5.TIMEFRAME_D1), 0, count)
        if rates is None or len(rates) == 0:
            return None
        df = pd.DataFrame(rates)
        idx = pd.to_datetime(df["time"], unit="s")     # naive, epoch-as-UTC — same shape as bitkub
        if MT5_TIMEZONE_OFFSET:
            idx = idx + pd.Timedelta(hours=MT5_TIMEZONE_OFFSET)
        df.index = idx
        df = df.rename(columns={"tick_volume": "volume"})   # forex has no real volume; tick count is the proxy
        return df[["open", "high", "low", "close", "volume"]].astype(float).sort_index()

    def get_symbol_info(self, symbol):
        """Cost-model / sizing inputs (spread, swap, contract size, tick value, volume step).
        None if the symbol is unknown to the broker."""
        ensure_connected()
        sym = resolve_symbol(symbol)
        info = mt5.symbol_info(sym)
        if info is None:
            return None
        return {
            "symbol": sym,
            "spread": info.spread,
            "swap_long": info.swap_long,
            "swap_short": info.swap_short,
            "contract_size": info.trade_contract_size,
            "tick_value": info.trade_tick_value,
            "volume_min": info.volume_min,
            "volume_step": info.volume_step,
        }

    def get_account(self):
        """Balance/equity/margin snapshot for the portfolio panel (T3). None if unreachable."""
        ensure_connected()
        a = mt5.account_info()
        if a is None:
            return None
        return {
            "balance": a.balance, "equity": a.equity, "margin": a.margin,
            "margin_free": a.margin_free, "profit": a.profit,
            "leverage": a.leverage, "currency": a.currency,
        }

    def get_positions(self):
        """Open positions (MT5-only portfolio feature, not backported to crypto). [] if none."""
        ensure_connected()
        positions = mt5.positions_get()
        if not positions:
            return []
        return [
            {"ticket": p.ticket, "symbol": p.symbol, "volume": p.volume,
             "type": p.type, "price_open": p.price_open, "price_current": p.price_current,
             "sl": p.sl, "tp": p.tp, "profit": p.profit, "swap": p.swap}
            for p in positions
        ]
