//+------------------------------------------------------------------+
//|  LockProfitLib.mqh — logic ล็อกกำไร (pure, testable)              |
//|                                                                  |
//|  mirror body/manage.py: lock_profit_sl(). แยกเป็น lib ให้ EA      |
//|  (LockProfit.mq5) กับ test (LockProfit_test.mq5) เรียกร่วมกัน      |
//+------------------------------------------------------------------+
#ifndef LOCKPROFIT_LIB_MQH
#define LOCKPROFIT_LIB_MQH

//+------------------------------------------------------------------+
//| กำไรถึง trigger_pts -> คืน SL ใหม่ที่ entry ± lock_pts (ล็อกกำไร);  |
//| ยังไม่ถึง/ล็อกแล้ว -> 0.0 (= ไม่ขยับ, one-shot ไม่ trail).          |
//+------------------------------------------------------------------+
double LockProfitSL(bool is_buy, double entry, double current_price,
                    double current_sl, double point, int digits,
                    int trigger_pts, int lock_pts)
  {
   // round 6dp กัน float dust ที่ boundary (4000.20-4000.00 ไม่ลงตัวเป๊ะใน double
   // -> 19.9999 < 20 ทำให้ไม่ trigger). ตรงกับ round(...,6) ฝั่ง Python manage.py
   double profit_pts = NormalizeDouble(((is_buy ? (current_price - entry)
                                : (entry - current_price)) / point), 6);
   if(profit_pts < trigger_pts)
      return(0.0);                                  // ยังไม่ถึง trigger

   double target = is_buy ? entry + lock_pts * point
                          : entry - lock_pts * point;
   target = NormalizeDouble(target, digits);

   if(current_sl > 0.0)                             // มี SL อยู่แล้ว
     {
      bool locked = is_buy ? (current_sl >= target)
                           : (current_sl <= target);
      if(locked)
         return(0.0);                               // one-shot: ล็อกแล้วไม่ขยับซ้ำ
     }
   return(target);
  }

#endif
