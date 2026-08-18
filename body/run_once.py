"""🏃 runner — senses -> strategy -> execution, 1 รอบจบ + log JSONL. cron ภายนอกเรียกซ้ำ.

ลูปเดินได้แม้ strategy ว่าง (decide -> None -> no-signal, ไม่ยิง). ทุก dependency ฉีดได้ (เทส)."""
import json
import pathlib

from body.broker import MT5Broker
from body.execution import place
from body.manage import manage_positions
from body.senses import sense
from body.strategy import decide
from autotrade.state import kill_switch_active, BANGKOK

_LOG = pathlib.Path(__file__).parent.parent / "output" / "trades.jsonl"


def _bangkok_midnight_ts(now=None):
    """unix ts ของเที่ยงคืนวันนี้ (Asia/Bangkok) — ขอบเขตรีเซ็ตของ loss cap รายวัน."""
    import datetime
    now = now or datetime.datetime.now(datetime.timezone.utc)
    midnight = now.astimezone(BANGKOK).replace(hour=0, minute=0, second=0, microsecond=0)
    return int(midnight.timestamp())


def build_limits_state(*, env=None, market_price=None, broker=None):
    """ประกอบ limits + state. real ต้องตั้ง AITRADE_MODE=real (default demo).
    loss_today = ขาดทุนสะสมวันนี้ (Asia/Bangkok) ดึงจาก broker MT5; ดึงไม่ได้ -> 0.0 (fail-safe)."""
    import os
    env = os.environ if env is None else env
    mode = "real" if str(env.get("AITRADE_MODE", "")).lower() == "real" else "demo"
    limits = {"max_lot": float(env.get("AITRADE_MAX_LOT", "0.10")),
              "max_loss_today": float(env.get("AITRADE_MAX_LOSS", "500")),
              "max_price_dev_pct": float(env.get("AITRADE_MAX_DEV", "0.02")),
              "mode": mode}
    loss_today = 0.0
    account_is_real = False
    if broker is not None:
        try:
            loss_today = max(0.0, -float(broker.realized_pnl_since(_bangkok_midnight_ts())))
        except Exception:
            loss_today = 0.0                       # history พัง/terminal ล่ม -> 0 ไม่ crash runner
        try:
            account_is_real = bool(broker.account_is_real())
        except Exception:
            # ponytail: อ่านบัญชีไม่ได้ -> False (ไม่บล็อก demo). terminal ที่ login บัญชีจริงจะอ่านได้ปกติ;
            # อ่านไม่ได้มักแปลว่า terminal ไม่ต่อ ซึ่ง order_send ก็ยิงไม่ออกอยู่แล้ว
            account_is_real = False
    state = {"kill_switch": kill_switch_active(env=env), "loss_today": loss_today,
             "market_price": market_price, "account_is_real": account_is_real}
    return limits, state


def _log(path, record):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def run_once(symbol="XAUUSDm", *, sense_fn=sense, decide_fn=decide, place_fn=place,
             broker=None, log_path=None, manage_fn=manage_positions, env=None):
    """1 รอบ: จัดการไม้เปิด(ล็อกกำไร) -> มอง -> ตัดสิน -> (ถ้ามีไม้) ยิง+ยืนยัน -> log."""
    import os
    env = os.environ if env is None else env
    log_path = log_path or _LOG
    broker = broker or MT5Broker()
    packet = sense_fn(symbol)

    # จัดการไม้ที่เปิดอยู่ก่อน: ล็อก SL ไปจุดกำไรเมื่อถึง trigger (never-raise ในตัว manage_fn เอง)
    trigger = float(env.get("AITRADE_LOCK_TRIGGER", "20"))
    lock = float(env.get("AITRADE_LOCK_PTS", "3"))
    moved = manage_fn(broker, symbol, trigger_pts=trigger, lock_pts=lock) if manage_fn else []
    if moved:
        _log(log_path, {"ts": packet.ts, "symbol": symbol, "status": "sl-locked", "moved": moved})

    signal = decide_fn(packet)

    if signal is None or getattr(signal, "action", "flat") == "flat":
        rec = {"ts": packet.ts, "symbol": symbol, "status": "no-signal"}
        _log(log_path, rec)
        return rec

    limits, state = build_limits_state(market_price=packet.numbers.get("price"), broker=broker)
    key = f"rex-{symbol}-{packet.ts}"
    result = place_fn(signal, key=key, broker=broker, limits=limits, state=state, symbol=symbol)
    rec = {"ts": packet.ts, "symbol": symbol, "key": key, "status": result.status,
           "ticket": result.ticket, "fill_price": result.fill_price,
           "slippage": result.slippage, "retcode": result.retcode,
           "reconciled": result.reconciled, "reasons": result.reasons}
    _log(log_path, rec)
    return rec


if __name__ == "__main__":
    print(run_once())
