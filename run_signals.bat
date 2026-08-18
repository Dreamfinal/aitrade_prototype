@echo off
REM P5 manual run — double-click to run the daily signal pipeline once (owner: "กดเองได้", no auto cron).
REM ingest -> analyze_all -> deepdive -> evaluate -> desktop toast per fired signal.
cd /d "%~dp0"
python -c "from signals.run import run_daily; from config import WATCHLIST; print('fired:', len(run_daily(WATCHLIST)), 'signal(s)')"
pause
