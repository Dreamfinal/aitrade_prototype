"""backtest/fable/strategy_c.py — Strategy C: buy & hold benchmark (Fable F2, stage-2b).

C is the "did any strategy beat just holding gold" yardstick — field 1 of every audit card
(task-2 §C). Buy the first bar of the window, hold to the last bar, no stop. Self-contained over
whatever bars it is handed (D1 by default); reuses CostModel for the one-time entry spread and the
overnight swap so the CFD figure is on the same cost basis as A/B/D.

Two numbers, because "buy & hold" means different things on different instruments (assumptions
stated explicitly, task-2 §C):
  - spot_return_pct : price move only + one entry spread. What holding physical/spot gold returns.
  - cfd_return_pct  : spot minus overnight swap for every night held (Wed x3). What holding a
                      LONG CFD position actually returns — gold's negative carry is brutal over
                      years, and that is the honest number to compare a CFD strategy against.
No R is reported: buy & hold has no stop, so there is no risk unit to normalise by (task-2 asks for
R "ถ้าเทียบ R ได้" — here it is not, and pretending otherwise would be dishonest).
"""
import pandas as pd

from backtest.fable.engine import CostModel


def _bars(data):
    if isinstance(data, str):
        data = pd.read_csv(data)
    df = pd.DataFrame(data) if not isinstance(data, pd.DataFrame) else data.copy()
    df = df.sort_values("time").reset_index(drop=True)
    df["time"] = pd.to_datetime(df["time"])
    return df


def buy_and_hold(bars, cost=None, on_cfd=True):
    """Buy the first bar's close, hold to the last bar's close. Returns a benchmark dict.
    swap is only meaningful on a CFD (on_cfd=True); on spot there is no overnight financing."""
    df = _bars(bars)
    if len(df) < 2:
        return {"strategy": "C", "n_bars": len(df), "note": "need >=2 bars", "spot_return_pct": 0.0,
                "cfd_return_pct": 0.0, "nights": 0, "wednesdays": 0}
    cost = cost or CostModel()

    entry_signal = float(df["close"].iloc[0])
    exit_signal = float(df["close"].iloc[-1])
    entry_net = cost.entry_fill(entry_signal, +1)      # pay the spread once, at entry
    exit_net = cost.exit_fill(exit_signal, +1)         # slippage on the way out
    spot_return_pct = (exit_net - entry_net) / entry_net * 100.0

    # nights = one rollover per day held (all but the last bar); Wednesdays charged x3.
    dates = df["time"].tolist()
    nights = len(df) - 1
    weds = sum(1 for k in range(0, nights) if pd.Timestamp(dates[k]).weekday() == 2)
    swap_usd = cost.overnight_swap_usd(+1, nights, weds)          # per oz (contract = 1 oz/lot)
    swap_pct = (swap_usd / entry_net) * 100.0 if on_cfd else 0.0
    cfd_return_pct = spot_return_pct + swap_pct

    return {
        "strategy": "C", "n_bars": len(df),
        "entry": entry_net, "exit": exit_net,
        "entry_time": str(dates[0]), "exit_time": str(dates[-1]),
        "spot_return_pct": spot_return_pct,      # price only + entry spread (physical/spot)
        "cfd_return_pct": cfd_return_pct,        # spot minus overnight swap (long CFD)
        "swap_pct": swap_pct, "nights": nights, "wednesdays": weds,
        "assumptions": ("spot_return_pct = price move + one entry spread, no financing; "
                        "cfd_return_pct also subtracts CostModel overnight swap every night "
                        f"(Wed x3), swap={swap_usd:+.2f} USD/oz over {nights} nights"),
    }


# ------------------------------------------------------------------ self-check
def _demo():
    # +10% clean move, tiny costs zeroed out so the arithmetic is exact and checkable.
    free = CostModel(spread_usd=0.0, slippage_usd=0.0, swap_long_pts=0.0)
    rows = [["2020-01-01", 100, 100, 100, 100.0], ["2020-01-02", 110, 110, 110, 110.0]]
    df = pd.DataFrame(rows, columns=["time", "open", "high", "low", "close"])
    r = buy_and_hold(df, cost=free, on_cfd=True)
    assert abs(r["spot_return_pct"] - 10.0) < 1e-9, f"expected +10%, got {r['spot_return_pct']}"
    assert abs(r["cfd_return_pct"] - 10.0) < 1e-9, "zero swap -> cfd == spot"
    assert r["nights"] == 1, "two bars -> one night held"

    # swap must drag the CFD figure below spot for a real long-financing cost.
    paid = CostModel(spread_usd=0.0, slippage_usd=0.0)          # default negative swap_long
    r2 = buy_and_hold(df, cost=paid, on_cfd=True)
    assert r2["cfd_return_pct"] < r2["spot_return_pct"], "long CFD swap is a cost"
    assert buy_and_hold(df, cost=paid, on_cfd=False)["swap_pct"] == 0.0, "spot pays no swap"

    print(f"strategy_c self-check OK: spot={r['spot_return_pct']:+.2f}%  "
          f"cfd(free)={r['cfd_return_pct']:+.2f}%  cfd(paid)={r2['cfd_return_pct']:+.2f}%  "
          f"({r['nights']} night)")


if __name__ == "__main__":
    _demo()
