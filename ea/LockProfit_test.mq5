//+------------------------------------------------------------------+
//|  LockProfit_test.mq5 — unit test ฝั่ง MQL5 ของ LockProfitSL()     |
//|                                                                  |
//|  mirror tests/body/test_manage.py (5 เคส pure). รัน: ลาก script   |
//|  ลงชาร์ตใดก็ได้ -> ดูผลที่ tab Experts (ALL PASS / FAIL).          |
//|  ไม่แตะ order/เงิน — เรียก LockProfitSL() ตรง ๆ ด้วยค่าคงที่.       |
//+------------------------------------------------------------------+
#property strict
#property script_show_inputs

#include "LockProfitLib.mqh"

int    g_pass = 0;
int    g_fail = 0;

// gold: point 0.01, digits 2, entry 4000.00; trigger 20 จุด, lock 3 จุด
#define PT      0.01
#define DG      2

//+------------------------------------------------------------------+
void check(string name, double got, double want)
  {
   if(MathAbs(got - want) < 1e-9)
     {
      g_pass++;
      PrintFormat("PASS  %-34s got=%.2f", name, got);
     }
   else
     {
      g_fail++;
      PrintFormat("FAIL  %-34s got=%.2f want=%.2f", name, got, want);
     }
  }

//+------------------------------------------------------------------+
void OnStart()
  {
   // 1) long ถึง trigger -> ล็อก SL ที่ entry+3จุด
   check("long_at_trigger",
         LockProfitSL(true, 4000.00, 4000.20, 3990.0, PT, DG, 20, 3), 4000.03);

   // 2) long ต่ำกว่า trigger (กำไร 19 จุด) -> 0 (ไม่ขยับ)
   check("long_below_trigger",
         LockProfitSL(true, 4000.00, 4000.19, 3990.0, PT, DG, 20, 3), 0.0);

   // 3) long ล็อกแล้ว (SL=4000.03 >= target) -> 0 (one-shot ไม่ trail)
   check("long_already_locked",
         LockProfitSL(true, 4000.00, 4000.50, 4000.03, PT, DG, 20, 3), 0.0);

   // 4) long ยังไม่มี SL (0) + ถึง trigger -> ตั้งให้
   check("long_no_stop_yet",
         LockProfitSL(true, 4000.00, 4000.20, 0.0, PT, DG, 20, 3), 4000.03);

   // 5) short ถึง trigger -> ล็อก SL ที่ entry-3จุด
   check("short_at_trigger",
         LockProfitSL(false, 4000.00, 3999.80, 4010.0, PT, DG, 20, 3), 3999.97);

   PrintFormat("==== LockProfit test: %d passed, %d failed ====", g_pass, g_fail);
   if(g_fail == 0)
      Print("ALL PASS");
  }
//+------------------------------------------------------------------+
