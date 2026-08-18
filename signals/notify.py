"""signals/notify.py — desktop toast push (P5_GATE §2).

No new dep: a PowerShell balloon via subprocess. `subprocess` is imported at module
scope so tests can patch notify.subprocess.run. Degrade-on-fail: a dead toast (headless
/ no GUI) logs and is swallowed, never sinking the run (mirrors scrape fragility §7).
"""
import subprocess


def _q(s):
    """Single-quote a value for a PowerShell string literal."""
    return "'" + str(s).replace("'", "''") + "'"


def push(signal):
    """Fire a desktop toast for one signal. Returns None always (fire-and-forget)."""
    title = f"{signal['coin']} · {signal['type']}"
    body = f"{signal.get('message_th', '')}\n{signal['disclaimer']}"
    # ponytail: PowerShell balloon — zero pip deps; OS draws it, headless just fails (swallowed).
    ps = ("Add-Type -AssemblyName System.Windows.Forms;"
          "$n=New-Object System.Windows.Forms.NotifyIcon;"
          "$n.Icon=[System.Drawing.SystemIcons]::Information;$n.Visible=$true;"
          f"$n.ShowBalloonTip(10000,{_q(title)},{_q(body)},"
          "[System.Windows.Forms.ToolTipIcon]::Info)")
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], timeout=15)
    except Exception as e:                  # degrade-on-fail by design: never raise
        print(f"[signals.notify] toast failed, swallowed: {e}")
    return None
