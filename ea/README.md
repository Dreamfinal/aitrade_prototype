# LockProfit EA — เกราะล็อกกำไรตอน Rex หลับ

`LockProfit.mq5` = ยาม set-and-forget ในตัว terminal: ไม้ไหนกำไรถึง trigger →
เลื่อน SL ไปจุดกำไรครั้งเดียวแล้วนิ่ง (**ไม่ trailing**). logic เดียวกับ
`body/manage.py: lock_profit_sl()` (เทสครอบที่ `tests/body/test_manage.py`).

## ทำไมเป็น EA ไม่ใช่ Python

EA วิ่งใน terminal ทุก tick 24 ชม. ขอแค่ terminal เปิด — ส่วน Python ต้องเปิด
3 อย่างค้าง (process + scheduler + terminal). EA = เกราะเฝ้าไม้; Python/Rex =
สมองคิดเข้าไม้ (ปลุกเป็นรอบ). 2 ฝั่งใช้สูตรเดียวกัน เลือกใช้ตัวใดตัวหนึ่งพอ
(อย่ารันซ้อน — จะแย่งกันเลื่อน SL ไม้เดียวกัน).

## ติดตั้ง — 2 ทาง

### ทาง A: headless (ผู้ช่วย/สคริปต์ทำเอง ไม่ต้องลาก) — แนะนำ

```bash
# 1. compile (headless ได้ ไม่ต้องเปิด MetaEditor):
MetaEditor64.exe /compile:"<data>\MQL5\Experts\LockProfit.mq5"
# 2. ฝัง EA ลงชาร์ต XAUUSDm + รีสตาร์ท MT5 ให้ EA ติดเอง:
python ea/ea_control.py attach
```

→ EA ติดชาร์ตเองอัตโนมัติ (พิสูจน์แล้ว: log ขึ้น `LockProfit started`). ดู `ea_control.py` ด้านล่าง.

### ทาง B: ลากมือ (ถ้าจะทำใน GUI)

1. F4 เปิด MetaEditor → ก๊อป `LockProfit.mq5` ลง `MQL5/Experts/` → F7 (0 error)
2. ลาก **LockProfit** จาก Navigator ลงชาร์ต **XAUUSDm**

### ⚠️ จุดเดียวที่ headless ไม่ได้ (ทั้ง 2 ทาง)

ปุ่ม **Algo Trading** (แถบบน) ต้องกดเป็น**เขียวเอง 1 ครั้ง** — MT5 ห้ามซอฟต์แวร์เปิด
(กันมัลแวร์สั่งบอท). กดทีเดียวค้างตลอด แม้รีสตาร์ท. หน้า EA มุมขวาบนชาร์ต: 😊=พร้อม 😞=Algo ปิด.

## คุม EA แบบ headless — `ea_control.py`

ผู้ช่วยสั่งได้โดยไม่ต้องแตะ GUI (EA อ่าน control file ที่ `Common\Files` ทุก 2 วิ):

```bash
python ea/ea_control.py status                      # ดูสถานะ
python ea/ea_control.py disable                     # ปิด EA (ไม้เปิดอยู่ไม่ถูกแตะ) — ทันที ไม่รีสตาร์ท
python ea/ea_control.py enable                      # เปิดกลับ
python ea/ea_control.py set --trigger 2000 --lock 300   # ปรับค่าสด
python ea/ea_control.py attach                      # ฝัง EA + รีสตาร์ท MT5
python ea/ea_control.py remove                      # ถอด EA + รีสตาร์ท
```

- `enable/disable/set` = เขียน control file → มีผลใน ~2 วิ **ไม่ต้องรีสตาร์ท**
- `attach/remove` = แก้ chart profile (.chr, auto-backup `.chr.bak`) + รีสตาร์ท terminal
- control file หาย → EA ใช้ค่า input default (เปิดทำงานปกติ) = fail-safe

## ตั้งค่า (input ตอนลากลงชาร์ต)

| input | default | ความหมาย |
| --- | --- | --- |
| `TriggerPoints` | `20` | กำไรกี่จุดถึงเลื่อน SL — ⚠️ Exness ทอง **digits=3 → point=0.001** (20 จุด = **$0.02** ไม่ใช่ $0.20!). ของจริงน่าจะ ~2000+ ($2.0) |
| `LockPoints` | `3` | เลื่อน SL ไปล็อกกำไรกี่จุด (entry ± นี้); 3 จุด = $0.003 — เล็กกว่า broker min-distance, ใช้ ~300+ ($0.30) |
| `MagicFilter` | `0` | `0` = ทุกไม้ของ symbol; ใส่เลข = เฉพาะ magic นั้น |
| `OnlyThisSymbol` | `true` | เฝ้าเฉพาะ symbol ของชาร์ตที่แปะ EA |

> Rex ยิงไม้ด้วย magic ต่างกันทุกไม้ (derive จาก key) → กรอง magic เดี่ยวไม่ได้;
> ใช้ `MagicFilter=0` (ทั้ง symbol) ถ้าชาร์ตนั้นมีแต่ไม้ของ Rex. ถ้ามีไม้มือปนกัน
> EA จะเฝ้าให้หมด — แยกชาร์ต/บัญชีถ้าไม่อยากให้ยุ่งไม้มือ.

## โครงไฟล์

| ไฟล์ | หน้าที่ |
| --- | --- |
| `LockProfitLib.mqh` | logic ล็อกกำไร (`LockProfitSL`) — EA + test เรียกร่วม |
| `LockProfit.mq5` | EA จริง (OnTick เฝ้าไม้) |
| `LockProfit_test.mq5` | unit test (Script) — mirror `tests/body/test_manage.py` 5 เคส |

## test (พิสูจน์ logic)

compile แล้วผ่าน 0/0. รัน assert จริง: ลาก **LockProfit_test** (Scripts ใน Navigator)
ลงชาร์ตใดก็ได้ → ดู tab **Experts** ต้องขึ้น `ALL PASS` (5 passed, 0 failed).
ไม่แตะ order/เงิน — เรียกฟังก์ชันตรง ๆ ด้วยค่าคงที่. logic ตรงกับฝั่ง Python ที่ผ่าน
`python -m pytest tests/body/test_manage.py` แล้ว.

## ข้อควรระวัง

- SL ที่เลื่อนต้องห่างราคาพ้น broker min-distance (`SYMBOL_TRADE_STOPS_LEVEL`) ไม่งั้น
  `PositionModify` เด้ง — log ไว้ที่ tab Experts, รอบ tick ถัดไปลองใหม่เอง
- ล็อกอยู่ในกำไรห่างราคาพออยู่แล้วโดยปกติ จึงไม่ clamp (เหมือนฝั่ง Python)
