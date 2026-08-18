"""ea_control.py — สั่ง LockProfit EA แบบ headless (ผู้ช่วยรันได้ ไม่ต้องแตะ GUI MT5).

2 ระดับ:
  - runtime (ไม่ต้องรีสตาร์ท MT5):  enable / disable / set / status
        เขียน control file ที่ Common\\Files; EA อ่านทุก 2 วิ (OnTimer) แล้วปรับตัวเอง.
  - install (ต้องรีสตาร์ท MT5):     attach / remove
        ฝัง/ถอด <expert> ใน chart profile (.chr) แล้วรีสตาร์ท terminal ให้ EA ติด/หลุดเอง.

ใช้:  python ea/ea_control.py disable
      python ea/ea_control.py set --trigger 200 --lock 30
      python ea/ea_control.py status
      python ea/ea_control.py attach        # ต้องยอมให้รีสตาร์ท MT5
      python ea/ea_control.py remove

ponytail: control file = แหล่งความจริงของ runtime; attach/remove ยุ่งกับ .chr + รีสตาร์ท
เลยแยกออกมา (รันบ่อย = ใช้ enable/disable, รัน 1 ครั้ง = attach)."""
import argparse
import os
import sys
import glob
import time
import subprocess

try:
    sys.stdout.reconfigure(encoding="utf-8")        # กัน UnicodeEncodeError บน console cp1252 (ข้อความไทย)
except Exception:
    pass

APPDATA = os.environ.get("APPDATA", "")
COMMON_FILES = os.path.join(APPDATA, "MetaQuotes", "Terminal", "Common", "Files")
CONTROL = os.path.join(COMMON_FILES, "lockprofit_control.txt")
TERMINAL_ROOT = os.path.join(APPDATA, "MetaQuotes", "Terminal")
EA_REL = os.path.join("MQL5", "Experts", "LockProfit.ex5")
SYMBOL = "XAUUSDm"


def _read_control():
    """control file -> dict. ไม่มีไฟล์ -> ค่า default (enabled)."""
    state = {"enabled": "1", "trigger": "20", "lock": "3"}
    if os.path.exists(CONTROL):
        with open(CONTROL, encoding="ascii", errors="ignore") as f:
            for line in f:
                if "=" in line:
                    k, v = line.split("=", 1)
                    state[k.strip()] = v.strip()
    return state


def _write_control(state):
    os.makedirs(COMMON_FILES, exist_ok=True)
    # ANSI/ascii ให้ตรงกับ FILE_ANSI ฝั่ง EA
    with open(CONTROL, "w", encoding="ascii") as f:
        f.write(f"enabled={state['enabled']}\n")
        f.write(f"trigger={state['trigger']}\n")
        f.write(f"lock={state['lock']}\n")


def _find_data_dir():
    """หา terminal data dir (hash folder) ที่มี LockProfit.ex5 อยู่."""
    for d in glob.glob(os.path.join(TERMINAL_ROOT, "*")):
        if os.path.isfile(os.path.join(d, EA_REL)):
            return d
    return None


def _find_terminal_exe(data_dir):
    """หา terminal64.exe: อ่าน origin.txt ใน data dir ก่อน, ไม่มีก็ค้น Program Files."""
    origin = os.path.join(data_dir, "origin.txt") if data_dir else None
    if origin and os.path.exists(origin):
        for enc in ("utf-16", "utf-8", "ascii"):
            try:
                p = open(origin, encoding=enc).read().strip().strip("\x00").strip()
                exe = os.path.join(p, "terminal64.exe")
                if os.path.exists(exe):
                    return exe
            except Exception:
                pass
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),):
        hits = glob.glob(os.path.join(base, "**", "terminal64.exe"), recursive=True)
        if hits:
            return hits[0]
    return None


# ---------- runtime commands (no restart) ----------

def cmd_status(_):
    s = _read_control()
    where = CONTROL if os.path.exists(CONTROL) else f"(ยังไม่มีไฟล์ -> EA ใช้ค่า input default)"
    print(f"enabled={s['enabled']} trigger={s['trigger']} lock={s['lock']}")
    print(f"control file: {where}")


def cmd_enable(_):
    s = _read_control(); s["enabled"] = "1"; _write_control(s)
    print("EA enabled (มีผลใน ~2 วิ)")


def cmd_disable(_):
    s = _read_control(); s["enabled"] = "0"; _write_control(s)
    print("EA disabled — หยุดเลื่อน SL (ไม้เปิดอยู่ไม่ถูกแตะ; EA ยังติดชาร์ต). มีผลใน ~2 วิ")


def cmd_set(args):
    s = _read_control()
    if args.trigger is not None:
        if args.trigger <= 0: sys.exit("trigger ต้อง > 0")
        s["trigger"] = str(args.trigger)
    if args.lock is not None:
        if args.lock <= 0: sys.exit("lock ต้อง > 0")
        s["lock"] = str(args.lock)
    _write_control(s)
    print(f"set trigger={s['trigger']} lock={s['lock']} (มีผลใน ~2 วิ)")


# ---------- install commands (restart MT5) ----------

EXPERT_BLOCK = (
    "<expert>\n"
    "name=LockProfit\n"
    "path=Experts\\LockProfit.ex5\n"
    "expertmode=1\n"
    "<inputs>\n"
    "MagicFilter=0\n"
    "TriggerPoints=20\n"
    "LockPoints=3\n"
    "OnlyThisSymbol=true\n"
    "</inputs>\n"
    "</expert>\n"
)


def _target_chr(data_dir):
    """หา .chr ของชาร์ต SYMBOL (อ่าน UTF-16). คืน (path, text) ของอันแรกที่เจอ."""
    charts = os.path.join(data_dir, "MQL5", "Profiles", "Charts")
    for chrfile in glob.glob(os.path.join(charts, "*", "*.chr")):
        try:
            txt = open(chrfile, encoding="utf-16").read()
        except Exception:
            continue
        if f"symbol={SYMBOL}\n" in txt or f"symbol={SYMBOL}\r" in txt:
            return chrfile, txt
    return None, None


def _restart_terminal(data_dir):
    exe = _find_terminal_exe(data_dir)
    if not exe:
        sys.exit("หา terminal64.exe ไม่เจอ — เปิด MT5 เองใหม่หลังแก้ profile")
    subprocess.run(["taskkill", "/IM", "terminal64.exe", "/F"],
                   capture_output=True)
    time.sleep(3)
    subprocess.Popen([exe])
    print(f"restarted: {exe}")


def cmd_attach(args):
    data_dir = _find_data_dir()
    if not data_dir:
        sys.exit("หา data dir (ที่มี LockProfit.ex5) ไม่เจอ — compile EA ลง Experts ก่อน")
    chrfile, txt = _target_chr(data_dir)
    if not chrfile:
        sys.exit(f"หา chart .chr ของ {SYMBOL} ไม่เจอ — เปิดชาร์ต {SYMBOL} ใน MT5 ก่อน 1 ครั้ง")
    if "<expert>" in txt:
        print(f"มี <expert> อยู่แล้วใน {os.path.basename(chrfile)} — ข้าม (ใช้ remove ก่อนถ้าจะเปลี่ยน)")
    else:
        open(chrfile + ".bak", "w", encoding="utf-16").write(txt)   # backup กัน profile พัง
        # ฝัง expert block ก่อน <window> แรก (โครง .chr: chart props -> expert -> windows)
        idx = txt.find("<window>")
        new = txt[:idx] + EXPERT_BLOCK + txt[idx:] if idx >= 0 else txt + EXPERT_BLOCK
        open(chrfile, "w", encoding="utf-16").write(new)
        print(f"ฝัง <expert> ลง {chrfile}")
    if not args.no_restart:
        _restart_terminal(data_dir)
    else:
        print("ยังไม่รีสตาร์ท (--no-restart) — EA จะติดเมื่อเปิด MT5 ใหม่")


def cmd_remove(args):
    data_dir = _find_data_dir()
    if not data_dir:
        sys.exit("หา data dir ไม่เจอ")
    chrfile, txt = _target_chr(data_dir)
    if not chrfile or "<expert>" not in txt:
        print("ไม่มี <expert> ในชาร์ต -> ไม่มีอะไรถอด")
        return
    s = txt.find("<expert>")
    e = txt.find("</expert>")
    if s >= 0 and e > s:
        e = e + len("</expert>\n")
        new = txt[:s] + txt[e:]
        open(chrfile, "w", encoding="utf-16").write(new)
        print(f"ถอด <expert> ออกจาก {chrfile}")
    if not args.no_restart:
        _restart_terminal(data_dir)


def main():
    p = argparse.ArgumentParser(description="คุม LockProfit EA แบบ headless")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status").set_defaults(func=cmd_status)
    sub.add_parser("enable").set_defaults(func=cmd_enable)
    sub.add_parser("disable").set_defaults(func=cmd_disable)
    ps = sub.add_parser("set"); ps.add_argument("--trigger", type=int); ps.add_argument("--lock", type=int)
    ps.set_defaults(func=cmd_set)
    pa = sub.add_parser("attach"); pa.add_argument("--no-restart", action="store_true")
    pa.set_defaults(func=cmd_attach)
    pr = sub.add_parser("remove"); pr.add_argument("--no-restart", action="store_true")
    pr.set_defaults(func=cmd_remove)
    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
