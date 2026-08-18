"""รัน:  python -m stocks          → สแกน S&P500 + Mag7
        python -m stocks --mag7   → สแกนแค่ Mag 7 (เร็ว ใช้เทสต์)
"""

import sys
from datetime import date
from pathlib import Path

from stocks.scanner import scan
from stocks.universe import MAG7, universe

OUT = Path(__file__).parent.parent / "output"


def main() -> None:
    if "--mag7" in sys.argv:
        tickers = MAG7
        print(f"สแกน Mag 7 ({len(tickers)} ตัว)")
    else:
        tickers = universe()
        print(f"สแกน S&P 500 + Mag 7 ({len(tickers)} ตัว)")

    result = scan(tickers)

    if result.empty:
        print("\n❌ ไม่มีหุ้นตัวไหนผ่านเกณฑ์วันนี้")
        return

    print(f"\n✅ ผ่านเกณฑ์ {len(result)} ตัว\n")
    print(result.to_string(index=False))

    OUT.mkdir(exist_ok=True)
    path = OUT / f"stocks_scan_{date.today()}.csv"
    result.to_csv(path, index=False)
    print(f"\n💾 {path}")


if __name__ == "__main__":
    main()
