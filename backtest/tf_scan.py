"""backtest/tf_scan.py — run the smart-money backtest on a resampled timeframe + lookback window.

Reuses build_signal_df + simulate_sm unchanged: load D1, slice last N years, resample to
weekly/monthly OHLCV, recompute fc_* on the new bars, simulate. Prints stats for COMBINED
(3 rules) and COT-only so the timeframe scan is comparable to the D1 Wave-5 report.

    python -m backtest.tf_scan --tf W --years 2
    python -m backtest.tf_scan --tf M --years 2
    python -m backtest.tf_scan --tf W --years 4

# ponytail: timeframe scan via resample, no new engine. Add intrabar fills only if a finding needs it.
"""
import argparse
import pandas as pd

from backtest.smartmoney_bt import build_signal_df, simulate_sm

_DATA = __import__("pathlib").Path(__file__).parent / "data"
_TF = {"W": "W", "M": "ME", "D": "D"}  # pandas resample rule; ME = month-end (W deprecated alias ok)


def load(years):
    px = pd.read_csv(_DATA / "xauusd_d1.csv", index_col=0, parse_dates=True)
    cot = pd.read_csv(_DATA / "cot_gold.csv", parse_dates=["date"])
    cutoff = px.index.max() - pd.DateOffset(years=years)
    return px[px.index >= cutoff], cot


def resample(px, tf):
    if tf == "D":
        return px
    agg = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    return px.resample(_TF[tf]).agg(agg).dropna()


def _line(label, s, buy_hold):
    return (f"  {label:<22} trades={s['n_trades']:>3}  win={s['win_rate']:>5.1f}%  "
            f"ret={s['total_return_pct']:>+7.1f}%  avgRR={s['avg_rr'] or 0:>4.2f}  "
            f"maxDD={s['max_drawdown_pct']:>6.1f}%  (buy&hold {buy_hold:+.0f}%)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tf", choices=list(_TF), default="W")
    ap.add_argument("--years", type=int, default=2)
    a = ap.parse_args()

    px, cot = load(a.years)
    bars = resample(px, a.tf)
    sig = build_signal_df(bars, cot)
    buy_hold = (bars["close"].iloc[-1] / bars["close"].iloc[0] - 1) * 100

    combined = simulate_sm(sig)
    cot_only = simulate_sm(sig[["open", "high", "low", "close", "volume", "ATR14", "fc_cot"]])

    print(f"\n=== TF={a.tf}  lookback={a.years}y  "
          f"({bars.index.min().date()} -> {bars.index.max().date()}, {len(bars)} bars) ===")
    print(_line("COMBINED (3 rules)", combined["stats"], buy_hold))
    print(_line("COT only (fade)", cot_only["stats"], buy_hold))


if __name__ == "__main__":
    main()
