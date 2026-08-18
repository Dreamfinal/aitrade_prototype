//+------------------------------------------------------------------+
//|  LockProfit.mq5 — เลื่อน SL ไป "จุดที่กำไร" ครั้งเดียวต่อไม้          |
//|                                                                  |
//|  ไม้กำไรถึง TriggerPoints จุด -> ดึง SL มาที่ entry ± LockPoints    |
//|  ครั้งเดียวแล้วนิ่ง (ไม่ใช่ trailing). เฝ้าทุก tick ใน terminal      |
//|  set-and-forget — ทำงานตอน Rex หลับ. logic เดียวกับ              |
//|  body/manage.py: lock_profit_sl().                               |
//+------------------------------------------------------------------+
#property copyright "AITrade / Rex"
#property version   "1.0"
#property strict

#include <Trade/Trade.mqh>
#include "LockProfitLib.mqh"          // LockProfitSL() — logic ร่วมกับ LockProfit_test.mq5

input long   MagicFilter   = 0;       // 0 = ทุกไม้ของ symbol นี้; ใส่เลข = เฉพาะ magic นั้น
input int    TriggerPoints = 20;      // กำไรกี่ "จุด" (point) ถึงเลื่อน SL (default ถ้าไม่มี control file)
input int    LockPoints     = 3;      // เลื่อน SL ไปล็อกกำไรกี่จุด (entry ± นี้)
input bool   OnlyThisSymbol = true;   // true = เฉพาะ symbol ของชาร์ตที่แปะ EA

// control file (Common\Files) — ให้ผู้ช่วยสั่ง enable/disable/ปรับค่า headless ไม่ต้องแตะ GUI
// เขียนผ่าน ea/ea_control.py. หาย/อ่านไม่ได้ -> ใช้ค่า input (เปิดทำงานปกติ).
#define CONTROL_FILE "lockprofit_control.txt"

CTrade trade;
bool   g_enabled = true;              // runtime state (override ได้จาก control file)
int    g_trigger = 20;
int    g_lock    = 3;

//+------------------------------------------------------------------+
//| อ่าน control file (key=value ต่อบรรทัด: enabled/trigger/lock).      |
//| ไม่มีไฟล์ = คงค่าเดิม (ไม่บล็อก). ป้องกัน assistant พิมพ์ผิด: ค่าเพี้ยน |
//| ข้ามไป ใช้ของเดิม.                                                  |
//+------------------------------------------------------------------+
void LoadControl()
  {
   int h = FileOpen(CONTROL_FILE, FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON);
   if(h == INVALID_HANDLE)
      return;                                       // ไม่มี control file -> ใช้ค่าเดิม
   while(!FileIsEnding(h))
     {
      string line = FileReadString(h);
      int eq = StringFind(line, "=");
      if(eq < 0) continue;
      string k = line; StringTrimLeft(k); StringTrimRight(k);
      string key = StringSubstr(line, 0, eq);
      string val = StringSubstr(line, eq + 1);
      StringTrimLeft(key); StringTrimRight(key);
      StringTrimLeft(val); StringTrimRight(val);
      if(key == "enabled")      g_enabled = (val == "1" || val == "true");
      else if(key == "trigger") { int v = (int)StringToInteger(val); if(v > 0) g_trigger = v; }
      else if(key == "lock")    { int v = (int)StringToInteger(val); if(v > 0) g_lock = v; }
     }
   FileClose(h);
  }

//+------------------------------------------------------------------+
int OnInit()
  {
   if(MagicFilter > 0)
      trade.SetExpertMagicNumber(MagicFilter);
   g_trigger = TriggerPoints;                       // เริ่มจากค่า input
   g_lock    = LockPoints;
   g_enabled = true;
   LoadControl();                                   // override ถ้ามี control file
   EventSetTimer(2);                                // refresh control file ทุก 2 วิ (ไม่อ่านทุก tick)
   PrintFormat("LockProfit started: trigger=%d lock=%d magic=%d onlySymbol=%s enabled=%s",
               g_trigger, g_lock, (int)MagicFilter,
               OnlyThisSymbol ? "yes" : "no", g_enabled ? "yes" : "no");
   return(INIT_SUCCEEDED);
  }

//+------------------------------------------------------------------+
void OnDeinit(const int reason) { EventKillTimer(); }

//+------------------------------------------------------------------+
void OnTimer() { LoadControl(); }                    // ผู้ช่วยแก้ control file -> มีผลใน 2 วิ

//+------------------------------------------------------------------+
void OnTick()
  {
   if(!g_enabled)
      return;                                        // ผู้ช่วยสั่งปิด (control file enabled=0)
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0 || !PositionSelectByTicket(ticket))
         continue;

      string sym = PositionGetString(POSITION_SYMBOL);
      if(OnlyThisSymbol && sym != _Symbol)
         continue;
      if(MagicFilter > 0 && PositionGetInteger(POSITION_MAGIC) != MagicFilter)
         continue;

      bool   is_buy = (PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY);
      double entry  = PositionGetDouble(POSITION_PRICE_OPEN);
      double cur_sl = PositionGetDouble(POSITION_SL);
      double tp     = PositionGetDouble(POSITION_TP);
      double point  = SymbolInfoDouble(sym, SYMBOL_POINT);
      int    digits = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
      if(point <= 0.0)
         continue;

      // ราคาฝั่งปิดไม้ (กำไรจริงที่ออกได้): buy ปิดที่ bid, sell ปิดที่ ask
      double cur = is_buy ? SymbolInfoDouble(sym, SYMBOL_BID)
                          : SymbolInfoDouble(sym, SYMBOL_ASK);

      double new_sl = LockProfitSL(is_buy, entry, cur, cur_sl, point, digits,
                                   g_trigger, g_lock);
      if(new_sl <= 0.0)
         continue;

      // ปล่อยให้ PositionModify เด้งเองถ้าชิด broker min-distance (รอบหน้าลองใหม่)
      // ส่ง tp เดิมไปด้วย ไม่งั้น TP โดนล้างเป็น 0
      if(!trade.PositionModify(ticket, new_sl, tp))
         PrintFormat("PositionModify #%I64u failed: sl=%.*f ret=%d",
                     ticket, digits, new_sl, trade.ResultRetcode());
     }
  }
//+------------------------------------------------------------------+
