"""W3 config — P6 limits as typed constants, two-tier (ceiling vs runtime), fail-closed.

P6_GATE §1: every guard number lives in config as a HARD CEILING (code-only) plus a
runtime setting that env may only tighten. A looser-than-ceiling or malformed value
must explode at import (fail-closed), never silently during a trade. Red until the
AUTOTRADE block + _validate_autotrade_limits + autotrade_limits() land in config.py.
"""
import importlib

import pytest

import config


@pytest.fixture
def fresh_config(monkeypatch):
    """Reload config under env overrides, then always restore a valid config.

    A bad override makes import raise; teardown undoes the env and reloads clean so the
    rest of the suite never sees a broken/looser config module.
    """
    def _reload(**env):
        for k, v in env.items():
            monkeypatch.setenv(k, v)
        return importlib.reload(config)

    yield _reload
    monkeypatch.undo()
    importlib.reload(config)


# ── hard ceilings are owner-locked (P6_GATE §1, code-only) ───────────────────
def test_config_ceilings_owner_locked():
    assert config.RISK_PCT_CEILING == 0.01
    assert config.MAX_POSITION_THB_CEILING == 500
    assert config.DAILY_CAP_THB_CEILING == 1_500
    assert config.MAX_TRADES_PER_DAY_CEILING == 3
    assert config.MIN_STOP_PCT_FLOOR == 0.005
    assert set(config.ALLOW_LIST_CEILING) == {"BTC", "ETH"}
    assert config.CONFIRM_EXPIRY_SEC == 60          # W3: declared only, no logic uses it


# ── default runtime settings sit at (or stricter than) the ceiling ───────────
def test_config_runtime_defaults():
    assert config.RISK_PCT == 0.005                 # default 0.5% (ceiling 1.0%)
    assert config.MAX_POSITION_THB == 500
    assert config.DAILY_CAP_THB == 1_500
    assert config.MAX_TRADES_PER_DAY == 3
    assert config.MIN_STOP_PCT == 0.005
    assert set(config.ALLOW_LIST) == {"BTC", "ETH"}


# ── fail-closed: a runtime value LOOSER than its ceiling explodes at import ───
def test_loose_risk_fails_closed(fresh_config):
    with pytest.raises(ValueError, match="RISK_PCT"):
        fresh_config(AUTOTRADE_RISK_PCT="0.02")      # > 1.0% ceiling


def test_loose_max_position_fails_closed(fresh_config):
    with pytest.raises(ValueError, match="MAX_POSITION"):
        fresh_config(AUTOTRADE_MAX_POSITION_THB="1000")


def test_loose_daily_cap_fails_closed(fresh_config):
    with pytest.raises(ValueError, match="DAILY_CAP"):
        fresh_config(AUTOTRADE_DAILY_CAP_THB="5000")


def test_loose_trade_count_fails_closed(fresh_config):
    with pytest.raises(ValueError, match="MAX_TRADES_PER_DAY"):
        fresh_config(AUTOTRADE_MAX_TRADES_PER_DAY="5")


def test_min_stop_below_floor_fails_closed(fresh_config):
    # a SMALLER min-stop is looser (lets stops sit tighter -> size can spike)
    with pytest.raises(ValueError, match="MIN_STOP_PCT"):
        fresh_config(AUTOTRADE_MIN_STOP_PCT="0.001")


def test_allow_list_outside_ceiling_fails_closed(fresh_config):
    with pytest.raises(ValueError, match="ALLOW_LIST"):
        fresh_config(AUTOTRADE_ALLOW_LIST="BTC,DOGE")  # DOGE not in {BTC,ETH}


def test_malformed_value_fails_closed(fresh_config):
    with pytest.raises((ValueError, TypeError)):
        fresh_config(AUTOTRADE_RISK_PCT="not-a-number")


# ── runtime MAY tighten below the ceiling (the whole point of two tiers) ──────
def test_runtime_may_tighten(fresh_config):
    cfg = fresh_config(AUTOTRADE_RISK_PCT="0.003", AUTOTRADE_MIN_STOP_PCT="0.01",
                       AUTOTRADE_MAX_POSITION_THB="300", AUTOTRADE_ALLOW_LIST="BTC")
    assert cfg.RISK_PCT == 0.003
    assert cfg.MIN_STOP_PCT == 0.01                 # stricter min-stop = fine
    assert cfg.MAX_POSITION_THB == 300
    assert set(cfg.ALLOW_LIST) == {"BTC"}


# ── the limits helper: one validated dict the pure modules get injected ──────
def test_autotrade_limits_helper_shape():
    limits = config.autotrade_limits()
    assert limits == {
        "risk_pct": 0.005,
        "max_position_thb": 500,
        "daily_cap_thb": 1_500,
        "max_trades_per_day": 3,
        "allow_list": ["BTC", "ETH"],
        "min_stop_pct": 0.005,
    }
    assert isinstance(limits, dict)                 # plain dict -> caller injects it


def test_allow_list_subset_of_watchlist():
    # ceiling must itself be a subset of the live watchlist (can't allow a coin we don't track)
    assert set(config.ALLOW_LIST_CEILING) <= set(config.WATCHLIST)
