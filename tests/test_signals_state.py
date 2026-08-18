"""P5 ก้อน A — signal state (per-coin last-seen diff store). SIG-ST-*.

Reuses output/cache.py (no new cache mechanism, P5_GATE §1.4). Soft-fail like
sentiment.read_cached: missing/corrupt -> None (caller treats as prev=None, first round).
Red until `signals/state.py` + `config.SIGNAL_STATE` exist.
"""
import config
from signals import state


def test_sig_st_roundtrip(tmp_path):
    cur = {"price": 110_000, "label": "bullish", "situation": "breakout",
           "confidence": 0.8}
    state.write("BTC", cur, cache_dir=tmp_path)
    assert state.read("BTC", cache_dir=tmp_path) == cur


def test_sig_st_read_missing_returns_none(tmp_path):
    assert state.read("BTC", cache_dir=tmp_path) is None          # nothing written yet


def test_sig_st_read_corrupt_returns_none(tmp_path):
    (tmp_path / "signal_state.json").write_text("{not valid json", encoding="utf-8")
    assert state.read("BTC", cache_dir=tmp_path) is None          # soft-fail, no throw


def test_sig_st_read_absent_coin_returns_none(tmp_path):
    state.write("BTC", {"price": 1}, cache_dir=tmp_path)
    assert state.read("ETH", cache_dir=tmp_path) is None          # other coin -> None


def test_sig_st_coins_are_independent(tmp_path):
    state.write("BTC", {"price": 1}, cache_dir=tmp_path)
    state.write("ETH", {"price": 2}, cache_dir=tmp_path)
    assert state.read("BTC", cache_dir=tmp_path) == {"price": 1}
    assert state.read("ETH", cache_dir=tmp_path) == {"price": 2}  # write doesn't clobber


def test_sig_st_signal_state_path_under_cache_dir():
    # the canonical state file lives under CACHE_DIR and is named signal_state.json
    assert str(config.CACHE_DIR) in str(config.SIGNAL_STATE)
    assert config.SIGNAL_STATE.name == "signal_state.json"
