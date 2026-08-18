"""backtest/fable/strategy_b.py — Strategy B: swing trend-follow on D1 (Fable F2, stage-2b).

B is the D1 counter-benchmark to the intraday ORB family. The intraday engine force-closes every
session and CANNOT hold overnight, so B is its own tiny self-contained runner over daily bars
(D-14, YAGNI: one D1 strategy is not worth a shared daily engine). It still REUSES the shared cost
model (spread/slippage/overnight swap) and feeds the same trade-dict shape as the engine, so the
downstream metrics/DSR/MC/walk-forward chain consumes it unchanged.

Rules (task-2 §B):
  long  when close > MA200(D1) AND price pulled back to EMA20 then reversed (close > yesterday high)
  SL    = most recent swing low (lowest low over the last `swing_lb` bars)
  trail = chandelier: highest-high-since-entry - ATR(14)*2 (SL only tightens, never loosens)
  exit  = stop hit, OR close < MA200 (close immediately), OR data end
  cost  = spread+slippage at entry (CostModel), overnight swap charged every night held (Wed x3)
  size  = $1 / SL_distance  ->  P&L in dollars == realized R, so net_ret carries R directly.

Everything is R-based like the engine: a full SL loss = 1R = $1, so swap (a USD/lot cost) becomes
R by dividing by SL_distance — the same $1/R sizing the intraday strategies use.
"""
import pandas as pd

from backtest.fable.engine import CostModel

NAME = "B"


def _bars(data):
    """Accept a DataFrame, a CSV path, or a list of (time,open,high,low,close) -> tidy DataFrame."""
    if isinstance(data, str):
        data = pd.read_csv(data)
    df = pd.DataFrame(data) if not isinstance(data, pd.DataFrame) else data.copy()
    df = df.sort_values("time").reset_index(drop=True)
    df["time"] = pd.to_datetime(df["time"])
    return df


def _indicators(df, atr_n=14):
    """MA200 / EMA20 / ATR(atr_n) as aligned columns (NaN during warmup -> no entries there)."""
    c = df["close"]
    df["ma200"] = c.rolling(200).mean()
    df["ema20"] = c.ewm(span=20, adjust=False).mean()
    prev_close = c.shift(1)
    tr = pd.concat([df["high"] - df["low"],
                    (df["high"] - prev_close).abs(),
                    (df["low"] - prev_close).abs()], axis=1).max(axis=1)
    df["atr"] = tr.rolling(atr_n).mean()
    return df


def _held_nights(dates, entry_i, exit_j):
    """Rollovers a position spans: one per day it is still open (entry_i .. exit_j-1).
    Wednesday rollovers are charged x3 by CostModel, so count them separately."""
    nights = exit_j - entry_i
    weds = sum(1 for k in range(entry_i, exit_j) if pd.Timestamp(dates[k]).weekday() == 2)
    return nights, weds


class SwingStrategy:
    """Swing trend-follow (long-only). `run(bars_d1)` -> (trades, skipped). Not the intraday
    strategy.py contract — a small self-contained API (D-14): its own loop, reusing CostModel."""
    name = NAME

    def __init__(self, cost=None, pullback_w=5, swing_lb=10, atr_mult=2.0):
        self.cost = cost or CostModel()
        self.pullback_w = pullback_w      # bars back over which a dip to EMA20 counts as a pullback
        self.swing_lb = swing_lb          # lookback for the swing-low that anchors the initial SL
        self.atr_mult = atr_mult          # chandelier multiple

    def run(self, bars_d1):
        df = _indicators(_bars(bars_d1))
        o, h, l, c = df["open"], df["high"], df["low"], df["close"]
        ma, ema, atr = df["ma200"], df["ema20"], df["atr"]
        dates = df["time"].tolist()
        n = len(df)
        cost = self.cost
        trades, skipped = [], []
        i = self.swing_lb
        while i < n:
            # --- entry test (flat) ---
            uptrend = c[i] > ma[i]
            pulled_back = l.iloc[max(0, i - self.pullback_w + 1): i + 1].min() <= ema[i]
            reclaimed = c[i] > ema[i]
            reversal = i > 0 and c[i] > h[i - 1]
            if not (uptrend and pulled_back and reclaimed and reversal):
                i += 1
                continue
            entry_signal = c[i]
            sl = l.iloc[max(0, i - self.swing_lb + 1): i + 1].min()   # recent swing low
            sl_dist = entry_signal - sl
            if sl_dist <= 0:
                skipped.append({"date": str(dates[i]), "reason": "sl_distance<=0"})
                i += 1
                continue

            # --- manage from the next bar ---
            hh = h[i]
            exit_j, exit_signal, reason = None, None, None
            j = i + 1
            while j < n:
                hh = max(hh, h[j])
                if not pd.isna(atr[j]):
                    sl = max(sl, hh - self.atr_mult * atr[j])     # chandelier trail, tighten only
                if l[j] <= sl:                                    # pessimism: stop before anything
                    exit_j, exit_signal, reason = j, sl, "trail_stop"
                    break
                if c[j] < ma[j]:                                  # trend broke -> close immediately
                    exit_j, exit_signal, reason = j, c[j], "ma_exit"
                    break
                j += 1
            if exit_j is None:                                    # ran off the end still open
                exit_j, exit_signal, reason = n - 1, c[n - 1], "data_end"

            nights, weds = _held_nights(dates, i, exit_j)
            entry_net = cost.entry_fill(entry_signal, +1)
            exit_net = cost.exit_fill(exit_signal, +1)
            price_R = (exit_net - entry_net) / sl_dist
            swap_R = cost.overnight_swap_usd(+1, nights, weds) / sl_dist   # reuse — no local formula
            net_ret = price_R + swap_R
            trades.append({
                "strategy": self.name, "session": str(dates[i].date()), "side": 1,
                "entry": entry_net, "exit": exit_net,
                "entry_time": str(dates[i]), "exit_time": str(dates[exit_j]),
                "net_ret": net_ret, "r": net_ret, "price_R": price_R, "swap_R": swap_R,
                "nights": nights, "wednesdays": weds, "exit_reason": reason,
                "bars_held": exit_j - i,
            })
            i = exit_j + 1                                        # one position at a time
        return trades, skipped


def run(bars_d1, **kw):
    """Module-level convenience wrapper."""
    return SwingStrategy(**kw).run(bars_d1)


# ------------------------------------------------------------------ self-check
def _synth():
    """Deterministic D1 path: long rising trend (close>MA200), a clean pullback-to-EMA20 + reversal
    that must trigger one long, then a crash that must stop it out overnight (nights>=1, swap<0)."""
    rows, price = [], 1000.0
    day = pd.Timestamp("2020-01-01")
    for i in range(230):
        price += 2.0                                     # steady uptrend -> close well above MA200
        rows.append([day, price - 1, price + 1, price - 1, price])
        day += pd.Timedelta(days=1)
    # pullback: dip low BELOW EMA20 (the steep trend keeps EMA ~16 under close), close reclaims
    # above EMA but stays below the prior bar's high (no reversal yet)
    base = rows[-1][4]
    rows.append([day, base, base, base - 25, base - 6]); day += pd.Timedelta(days=1)
    # reversal bar: close breaks above the pullback bar's high, still in uptrend
    pb_high = rows[-1][2]
    rows.append([day, base - 6, base + 8, base - 6, pb_high + 5]); day += pd.Timedelta(days=1)
    # hold a couple bars, then a crash that punches through the swing-low stop
    for _ in range(2):
        top = rows[-1][4]
        rows.append([day, top, top + 2, top - 1, top + 1]); day += pd.Timedelta(days=1)
    crash = rows[-1][4]
    rows.append([day, crash, crash, crash - 80, crash - 78]); day += pd.Timedelta(days=1)
    return pd.DataFrame(rows, columns=["time", "open", "high", "low", "close"])


def _demo():
    df = _synth()
    trades, skipped = SwingStrategy().run(df)
    assert trades, "expected at least one swing trade on the synthetic pullback"
    t = trades[0]
    assert isinstance(t["net_ret"], float) and t["net_ret"] == t["net_ret"], "net_ret must be finite"
    assert t["side"] == 1, "B is long-only"
    assert t["nights"] >= 1, "a swing trade is held overnight"
    assert t["swap_R"] < 0, "long overnight swap is a cost -> must drag net_ret down"
    assert abs(t["net_ret"] - (t["price_R"] + t["swap_R"])) < 1e-9, "net_ret = price_R + swap_R"
    assert t["net_ret"] < t["price_R"], "swap must make net worse than raw price move"

    # night counting: Wed rollover (weekday 2) counted, and nights = exit_i - entry_i
    dates = [pd.Timestamp("2020-01-06") + pd.Timedelta(days=k) for k in range(6)]  # Mon..Sat
    nights, weds = _held_nights(dates, 0, 4)   # spans Mon,Tue,Wed,Thu rollovers
    assert nights == 4 and weds == 1, f"expected 4 nights / 1 Wed, got {nights}/{weds}"

    print(f"strategy_b self-check OK: {len(trades)} trade(s), {len(skipped)} skipped; "
          f"first net_ret={t['net_ret']:+.4f}R (price={t['price_R']:+.4f} swap={t['swap_R']:+.4f}, "
          f"{t['nights']}n/{t['wednesdays']}wed, exit={t['exit_reason']})")


if __name__ == "__main__":
    _demo()
