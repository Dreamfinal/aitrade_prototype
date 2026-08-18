# วิทยายุทธ 2 — Stage 1 พฤติกรรมวัน range_wide (Dex, 2026-07-24 · mission m-20260723-103955-065)

> ตัวเลข canonical → `reports/vityayut2_stage1_behavior.json` (regenerate:
> `PYTHONUTF8=1 python -m backtest.fable.stage1_regime_behavior`) · โค้ด:
> `backtest/fable/stage1_regime_behavior.py` · input: 155 วัน `range_wide` จาก
> `stage0_verify.json` (โค้ดจริง ไม่ใช่ตัวประมาณของ Rex) · **เฉพาะบาร์หลัง 06:00Z** (D-11 no-lookahead)

## pre-registered read: |t| > 2.4 (Bonferroni ~3 สมมติฐาน)

| # | measure | t | n | อ่านผล |
|---|---|---|---|---|
| 1 | continuation (long-box) | **+0.57** | 76 | ไม่ผ่าน |
| 1 | continuation (short-box) | **−0.62** | 79 | ไม่ผ่าน |
| 2 | EU-range vs NY-range (paired) | **−3.09** (p=0.002) | 155 | **ผ่าน** |
| 3 | \|move หลัง 06:00Z\| vs spread $0.24 | **+11.71** | 155 | **ผ่าน** (ดู caveat) |

**≥1 ตัวผ่าน → structure exists → Stage 2 (Rex เคาะ) เดินต่อได้** ตาม pre-registered rule

## รายละเอียด + caveat (Rex ตีความต่อ)

1. **continuation vs reversal: ไม่มีนัยสำคัญทั้งสองทิศ** (t เล็กมาก, |t|<1) — ทิศของ box (00→06Z) ไม่บอก
   ทิศบ่ายต่อ ไม่ขัดกับ fade-test ของ Rex ใน stage 0 (นั่นวัดพฤติกรรม**ภายใน**กรอบ 00-06Z เอง คนละ
   horizon กับตัวนี้ที่วัด 06Z→ปิดวัน)
2. **EU vs NY range: NY กว้างกว่า EU อย่างมีนัยสำคัญ** (median NY $51.1 vs EU $42.6, t=−3.09,
   p=0.0024) — ความผันผวนวัน range_wide กระจุกช่วงบ่าย/NY ไม่ใช่กระจายเท่ากันทั้งวัน
3. **⚠️ move size vs spread — ผ่านแบบเกือบตายตัว ไม่ใช่หลักฐานทิศทาง:** move เฉลี่ยหลัง 06:00Z ≈ $45
   เทียบ spread $0.24 (ratio ~190x) — วัน range_wide ที่นิยามจาก box กว้างอยู่แล้ว แทบจะการันตีว่า move
   ทั้งวันใหญ่กว่า spread เสมอ **นี่คือ "ขนาดพอเลี้ยงต้นทุน" ไม่ใช่ "ทิศทางพยากรณ์ได้"** — อย่าอ่านเป็น
   edge ทิศทาง

## สรุปให้ Stage 2 (Rex)

- ไม่มีทิศทาง continuation/reversal ที่เชื่อถือได้จากทิศ box เดิม (measure 1 ตก)
- แต่มี**จังหวะ**ที่ชัด (measure 2): NY session คือช่วงที่ movement กระจุกในวัน range_wide — ถ้าเลือก
  ครอบครัวท่าใน stage 2 อาจสนใจ**เข้าช่วง NY** มากกว่าเช้า
- ต้นทุนไม่ใช่ปัญหา (measure 3, แต่เป็นผลที่คาดได้อยู่แล้วจากนิยาม range_wide เอง) — เรื่องที่ต้องตัดสิน
  จริงคือ**ทิศทาง**และ**จุดเข้า** ไม่ใช่ว่า "คุ้มต้นทุนไหม"
