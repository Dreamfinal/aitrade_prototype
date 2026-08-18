"""US equity universe: S&P 500 plus the Magnificent Seven."""

import io

import pandas as pd
import requests

MAG7 = ["AAPL", "MSFT", "GOOGL", "AMZN", "NVDA", "META", "TSLA"]

_SP500_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
_UA = {"User-Agent": "AITradePrototype/1.0 (educational market scanner)"}


def sp500() -> list[str]:
    """Fetch S&P 500 symbols and fail loudly if the source schema changes."""
    resp = requests.get(_SP500_URL, headers=_UA, timeout=30)
    resp.raise_for_status()
    table = pd.read_html(io.StringIO(resp.text))[0]
    if "Symbol" not in table.columns:
        raise RuntimeError(f"Wikipedia table schema changed: {list(table.columns)}")
    return [symbol.replace(".", "-") for symbol in table["Symbol"].tolist()]


def universe() -> list[str]:
    """Return a deduplicated S&P 500 plus Magnificent Seven universe."""
    return sorted(set(sp500()) | set(MAG7))

