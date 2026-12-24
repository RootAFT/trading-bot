"""
Backtest of three extra safety rules on top of the original strategies:
  market   = only buy when SPY closes above its 200-day average
  cooldown = don't buy a stock again within 14 calendar days of last buying it
  earnings = don't buy AAPL / MSFT / NVDA in the ~2 weeks before their usual
             earnings dates (approximate windows; ETFs are never blocked)
"""
import random
import pandas as pd
import backtest as bt

TICKERS = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA"]

# Approximate pre-earnings windows (month, first day, last day) when new buys are blocked.
EARNINGS_WINDOWS = {
    "AAPL": [(1, 18, 31), (4, 18, 30), (5, 1, 3), (7, 18, 31), (8, 1, 3), (10, 18, 31), (11, 1, 3)],
    "MSFT": [(1, 15, 31), (4, 15, 30), (7, 15, 31), (10, 15, 31)],
    "NVDA": [(2, 12, 28), (5, 12, 31), (8, 12, 31), (11, 10, 25)],
}


def in_earnings_window(t, day):
    for m, a, b in EARNINGS_WINDOWS.get(t, []):
        if day.month == m and a <= day.day <= b:
            return True
    return False


def run(data, kind, target=0.05, stop=0.03, market=False, cooldown=False, earnings=False, order=None):
    order = order or list(data)
    sig = {t: bt.signals(data[t], kind) for t in order}
    spy = data["SPY"]["Close"]
    spy_ok = spy > spy.rolling(200).mean()
    dates = sorted(set().union(*[d.index for d in data.values()]))
    cash, pos, trades, curve, day_loss, last_buy = bt.START_CASH, None, [], [], {}, {}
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
                elif pos["held"] >= bt.MAX_HOLD:
                    px = bar["Close"]
                if px is not None:
                    proceeds = pos["sh"] * px * (1 - bt.SLIP)
                    pnl = proceeds - pos["cost"]
                    cash += proceeds
                    if pnl < 0:
                        day_loss[day] = day_loss.get(day, 0) - pnl
                    trades.append(dict(t=pos["t"], pnl=pnl))
                    pos = None
        if pos is None and day_loss.get(day, 0) < bt.DAILY_STOP and i + 1 < len(dates):
            nxt = dates[i + 1]
            if not (market and not bool(spy_ok.get(day, False))):
                for t in order:
                    s = sig[t]
                    if not (day in s.index and s.loc[day] and nxt in data[t].index):
                        continue
                    if cooldown and t in last_buy and (nxt - last_buy[t]).days < 14:
                        continue
                    if earnings and in_earnings_window(t, nxt):
                        continue
                    p = data[t].loc[nxt, "Open"] * (1 + bt.SLIP)
                    pos = dict(t=t, sh=cash / p, cost=cash, held=-1, tgt=p * (1 + target), stop=p * (1 - stop))
                    last_buy[t] = nxt
                    cash = 0.0
                    break
        value = cash + (pos["sh"] * data[pos["t"]]["Close"].asof(day) if pos else 0)
        curve.append((day, value))
    return pd.DataFrame(trades), pd.Series(dict(curve))


def evaluate(data, kind, stop, **flags):
    tr, c = run(data, kind, stop=stop, **flags)
    # luck check: 20 random tie-break orders
    random.seed(0)
    finals = []
    for _ in range(20):
        o = TICKERS[:]
        random.shuffle(o)
        finals.append(run(data, kind, stop=stop, order=o, **flags)[1].iloc[-1])
    finals.sort()
    halves = []
    for lo, hi in [("2016-11-01", "2021-11-22"), ("2021-11-23", "2026-12-31")]:
        sub = {t: d.loc[lo:hi] for t, d in data.items()}
        halves.append(run(sub, kind, stop=stop, **flags)[1].iloc[-1])
    return dict(trades=len(tr), win_rate=f"{(tr.pnl > 0).mean():.0%}" if len(tr) else "-",
                final=round(c.iloc[-1]), luck_range=f"${finals[0]:.0f}–${finals[-1]:.0f}",
                luck_median=round(finals[len(finals) // 2]),
                first5y=f"{halves[0] / 500 - 1:+.0%}", last5y=f"{halves[1] / 500 - 1:+.0%}",
                worst_drop=f"{(c / c.cummax() - 1).min():.0%}")


if __name__ == "__main__":
    loaded = bt.load("data")
    data = {t: loaded[t] for t in TICKERS}
    variants = [("original", {}), ("+ market filter", dict(market=True)), ("+ cooldown", dict(cooldown=True)),
                ("+ earnings", dict(earnings=True)), ("+ all three", dict(market=True, cooldown=True, earnings=True))]
    rows = []
    for kind, stop, label in [("momentum", 0.03, "Momentum +5/-3"), ("dip", 0.05, "Dip +5/-5")]:
        for name, flags in variants:
            rows.append(dict(strategy=f"{label} {name}", **evaluate(data, kind, stop, **flags)))
    for t in ["SPY", "QQQ"]:
        s = data[t]["Close"]
        rows.append(dict(strategy=f"Hold {t}", final=round(500 * s.iloc[-1] / s.iloc[0]),
                         first5y=f"{s.loc[:'2021-11-22'].iloc[-1] / s.iloc[0] - 1:+.0%}",
                         last5y=f"{s.iloc[-1] / s.loc['2021-11-23':].iloc[0] - 1:+.0%}",
                         worst_drop=f"{(s / s.cummax() - 1).min():.0%}"))
    df = pd.DataFrame(rows).fillna("")
    pd.set_option("display.width", 250)
    print(df.to_string(index=False))
    df.to_csv("filter_results.csv", index=False)
