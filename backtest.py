"""
Swing-trading backtest for the Robinhood bot.

Rules (from your answers):
  - Trades: SPY, QQQ, AAPL, MSFT, NVDA
  - Account: $500, one trade at a time, whole account per trade (fractional shares)
  - Exit: +5% profit target, stop-loss (default -10%), or after 5 trading days
  - Daily stop: no new trades after losing $50 in a day
  - Two entry ideas tested side by side:
      dip      = buy after the price falls 3 days in a row while in a long-term uptrend
      momentum = buy when the price closes at a new 20-day high
Costs: Robinhood charges no commission; we assume 0.05% slippage each way.

Usage:  python3 backtest.py data_folder/
  data_folder holds one CSV per ticker (e.g. SPY.csv) with Date, Open, High, Low, Close.
"""
import sys, glob, os
import pandas as pd

START_CASH = 500.0
SLIP = 0.0005
MAX_HOLD = 5
DAILY_STOP = 50.0


def load(folder):
    data = {}
    for f in glob.glob(os.path.join(folder, "*.csv")):
        t = os.path.splitext(os.path.basename(f))[0].upper()
        d = pd.read_csv(f)
        d.columns = [c.strip().title().replace("Close/Last", "Close") for c in d.columns]
        for c in ["Open", "High", "Low", "Close"]:
            d[c] = pd.to_numeric(d[c].astype(str).str.replace("$", "").str.replace(",", ""), errors="coerce")
        d["Date"] = pd.to_datetime(d["Date"])
        d = d.sort_values("Date").set_index("Date").dropna(subset=["Close"])
        data[t] = d
    return data


def signals(d, kind):
    c = d["Close"]
    if kind == "dip":
        down3 = (c < c.shift(1)) & (c.shift(1) < c.shift(2)) & (c.shift(2) < c.shift(3))
        return down3 & (c > c.rolling(200).mean())
    if kind == "momentum":
        return c >= c.rolling(20).max()
    raise ValueError(kind)


def run(data, kind, target=0.05, stop=0.10):
    sig = {t: signals(d, kind) for t, d in data.items()}
    dates = sorted(set().union(*[d.index for d in data.values()]))
    cash, pos, trades, curve = START_CASH, None, [], []
    day_loss = {}
    for i, day in enumerate(dates):
        # manage open position
        if pos:
            d = data[pos["t"]]
            if day in d.index:
                bar = d.loc[day]
                pos["held"] += 1
                exit_px = None
                if bar["Open"] <= pos["stop"]:
                    exit_px, why = bar["Open"], "stop (gap)"
                elif bar["Low"] <= pos["stop"]:
                    exit_px, why = pos["stop"], "stop"
                elif bar["Open"] >= pos["tgt"]:
                    exit_px, why = bar["Open"], "target (gap)"
                elif bar["High"] >= pos["tgt"]:
                    exit_px, why = pos["tgt"], "target"
                elif pos["held"] >= MAX_HOLD:
                    exit_px, why = bar["Close"], "time"
                if exit_px is not None:
                    proceeds = pos["sh"] * exit_px * (1 - SLIP)
                    pnl = proceeds - pos["cost"]
                    cash += proceeds
                    if pnl < 0:
                        day_loss[day] = day_loss.get(day, 0) - pnl
                    trades.append(dict(ticker=pos["t"], entry=pos["date"], exit=day,
                                       pnl=pnl, ret=pnl / pos["cost"], why=why))
                    pos = None
        # new entry at next day's open if a signal fired today
        if pos is None and day_loss.get(day, 0) < DAILY_STOP and i + 1 < len(dates):
            nxt = dates[i + 1]
            for t, s in sig.items():
                if day in s.index and s.loc[day] and nxt in data[t].index:
                    px = data[t].loc[nxt, "Open"] * (1 + SLIP)
                    sh = cash / px
                    pos = dict(t=t, date=nxt, sh=sh, cost=cash, held=-1,
                               tgt=px * (1 + target), stop=px * (1 - stop))
                    cash = 0.0
                    break
        value = cash + (pos["sh"] * data[pos["t"]]["Close"].asof(day) if pos else 0)
        curve.append((day, value))
    return pd.DataFrame(trades), pd.Series(dict(curve))


def summary(name, tr, curve):
    if tr.empty:
        return dict(strategy=name, trades=0)
    dd = (curve / curve.cummax() - 1).min()
    return dict(strategy=name, trades=len(tr),
                win_rate=f"{(tr.pnl > 0).mean():.0%}",
                avg_win=f"${tr[tr.pnl > 0].pnl.mean():.2f}",
                avg_loss=f"${tr[tr.pnl <= 0].pnl.mean():.2f}",
                final=f"${curve.iloc[-1]:.0f}",
                total_return=f"{curve.iloc[-1] / START_CASH - 1:.0%}",
                worst_drop=f"{dd:.0%}")


if __name__ == "__main__":
    data = load(sys.argv[1])
    rows = []
    for kind in ["dip", "momentum"]:
        for stop in [0.10, 0.05, 0.03]:
            tr, curve = run(data, kind, stop=stop)
            rows.append(summary(f"{kind}, +5% target / -{int(stop*100)}% stop", tr, curve))
    # benchmark: just buy SPY and hold
    if "SPY" in data:
        s = data["SPY"]["Close"]
        rows.append(dict(strategy="Benchmark: buy SPY and hold",
                         final=f"${START_CASH * s.iloc[-1] / s.iloc[0]:.0f}",
                         total_return=f"{s.iloc[-1] / s.iloc[0] - 1:.0%}",
                         worst_drop=f"{(s / s.cummax() - 1).min():.0%}"))
    print(pd.DataFrame(rows).fillna("").to_string(index=False))
