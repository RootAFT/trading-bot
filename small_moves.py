"""
"Small dips, small gains, depending on direction" strategy test.

Direction = is SPY above (up) or below (down) its 50-day average?
  Up:   buy a stock/ETF that is above its own 50-day average after a small dip
        (a 1%+ one-day drop, or 2 down days in a row), sell at a small profit target.
  Down: either stay in cash, or buy an inverse S&P 500 fund (like SH) after the
        market has a small up day, with the same small target.
Exits: profit target, stop-loss, or after 3 trading days.

The inverse fund is simulated from SPY's daily moves (SH-style, -1x daily, fees ignored).
"""
import random
import pandas as pd
import backtest as bt

TICKERS = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA"]


def make_inverse(spy):
    prev = spy["Close"].shift(1)
    r_close = spy["Close"] / prev - 1
    inv_close = 100 * (1 - r_close.fillna(0)).cumprod()
    inv_prev = inv_close.shift(1)
    inv = pd.DataFrame(index=spy.index)
    inv["Close"] = inv_close
    inv["Open"] = inv_prev * (1 - (spy["Open"] / prev - 1))
    inv["High"] = inv_prev * (1 - (spy["Low"] / prev - 1))
    inv["Low"] = inv_prev * (1 - (spy["High"] / prev - 1))
    return inv.dropna()


def dip_signal(d, trigger):
    c = d["Close"]
    if trigger == "1day_1pct":
        dip = c / c.shift(1) - 1 <= -0.01
    else:  # 2 down days
        dip = (c < c.shift(1)) & (c.shift(1) < c.shift(2))
    return dip & (c > c.rolling(50).mean())


def build_signals(data, trigger, down_mode):
    spy = data["SPY"]["Close"]
    up = spy > spy.rolling(50).mean()
    sig = {t: dip_signal(data[t], trigger) & up.reindex(data[t].index, fill_value=False) for t in TICKERS}
    if down_mode == "inverse":
        r = spy / spy.shift(1) - 1
        bounce = (r >= 0.01) if trigger == "1day_1pct" else ((spy > spy.shift(1)) & (spy.shift(1) > spy.shift(2)))
        sig["INV"] = (bounce & ~up).reindex(data["INV"].index, fill_value=False)
    return sig


def run(data, sig, target, stop, max_hold=3, order=None):
    order = order or list(sig)
    dates = sorted(set().union(*[data[t].index for t in sig]))
    cash, pos, trades, curve, day_loss = bt.START_CASH, None, [], [], {}
    for i, day in enumerate(dates):
        if pos:
            d = data[pos["t"]]
            if day in d.index:
                bar = d.loc[day]
                pos["held"] += 1
                px = None
                if bar["Open"] <= pos["stop"]:
                    px = bar["Open"]
                elif bar["Low"] <= pos["stop"]:
                    px = pos["stop"]
                elif bar["Open"] >= pos["tgt"]:
                    px = bar["Open"]
                elif bar["High"] >= pos["tgt"]:
                    px = pos["tgt"]
                elif pos["held"] >= max_hold:
                    px = bar["Close"]
                if px is not None:
                    proceeds = pos["sh"] * px * (1 - bt.SLIP)
                    pnl = proceeds - pos["cost"]
                    cash += proceeds
                    if pnl < 0:
                        day_loss[day] = day_loss.get(day, 0) - pnl
                    trades.append(dict(t=pos["t"], pnl=pnl, ret=pnl / pos["cost"]))
                    pos = None
        if pos is None and day_loss.get(day, 0) < bt.DAILY_STOP and i + 1 < len(dates):
            nxt = dates[i + 1]
            for t in order:
                s = sig[t]
                if day in s.index and bool(s.loc[day]) and nxt in data[t].index:
                    p = data[t].loc[nxt, "Open"] * (1 + bt.SLIP)
                    pos = dict(t=t, sh=cash / p, cost=cash, held=-1, tgt=p * (1 + target), stop=p * (1 - stop))
                    cash = 0.0
                    break
        value = cash + (pos["sh"] * data[pos["t"]]["Close"].asof(day) if pos else 0)
        curve.append((day, value))
    return pd.DataFrame(trades), pd.Series(dict(curve))


def halves(data, trigger, down, target, stop):
    out = []
    for lo, hi in [("2016-11-01", "2021-11-22"), ("2021-11-23", "2026-12-31")]:
        sub = {t: d.loc[lo:hi] for t, d in data.items()}
        out.append(run(sub, build_signals(sub, trigger, down), target, stop)[1].iloc[-1] / 500 - 1)
    return out


def luck(data, sig, target, stop, n=20):
    random.seed(0)
    finals = []
    for _ in range(n):
        o = list(sig)
        random.shuffle(o)
        finals.append(run(data, sig, target, stop, order=o)[1].iloc[-1])
    finals.sort()
    return finals[0], finals[len(finals) // 2], finals[-1]


if __name__ == "__main__":
    loaded = bt.load("data")
    data = {t: loaded[t] for t in TICKERS}
    data["INV"] = make_inverse(data["SPY"])
    rows = []
    for down in ["cash", "inverse"]:
        for trigger in ["1day_1pct", "2down"]:
            sig = build_signals(data, trigger, down)
            for target in [0.015, 0.02, 0.03]:
                for stop in [0.02, 0.03]:
                    tr, c = run(data, sig, target, stop)
                    h1, h2 = halves(data, trigger, down, target, stop)
                    inv = tr[tr.t == "INV"] if len(tr) else tr
                    rows.append(dict(down=down, trigger=trigger, target=f"+{target:.1%}", stop=f"-{stop:.0%}",
                                     trades=len(tr), win=f"{(tr.pnl > 0).mean():.0%}", final=round(c.iloc[-1]),
                                     first5y=f"{h1:+.0%}", last5y=f"{h2:+.0%}",
                                     worst_drop=f"{(c / c.cummax() - 1).min():.0%}",
                                     inv_trades=len(inv), inv_pnl=round(inv.pnl.sum()) if len(inv) else 0))
    df = pd.DataFrame(rows)
    pd.set_option("display.width", 250)
    print(df.to_string(index=False))
    df.to_csv("small_moves_results.csv", index=False)
