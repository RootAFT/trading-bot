"""
Paper trader: runs the backtest rules on live daily prices with fake money.

Runs once per weekday after the market closes (via GitHub Actions). For each new
trading day it:
  1. fills yesterday's buy signal at today's opening price
  2. checks the open trade against the +5% target, the stop-loss and the 5-day limit
  3. looks for a new buy signal at today's close (bought at the next day's open)
Results are saved in the paper/ folder: summary.md, one trades file and one state file per strategy.

Normal run (downloads prices):   python paper_trade.py
Test run on local CSVs:          python paper_trade.py --csv data --start 2016-11-23 --state /tmp/test --no-halt
"""
import argparse, json, os
import pandas as pd
import backtest as bt

TICKERS = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA"]
STRATEGIES = {
    "momentum_5_3": dict(label="Best overall: momentum, +5% / -3%", kind="momentum", target=0.05, stop=0.03),
    "dip_5_5": dict(label="Fastest recently: buy the dip, +5% / -5%", kind="dip", target=0.05, stop=0.05),
    # Added 2026-12-23 after testing extra rules; replayed from the same start date as the others
    "dip_5_5_mkt": dict(label="Dip + market filter, +5% / -5%", kind="dip", target=0.05, stop=0.05, market=True),
}
START_DATE = "2026-11-23"
HALT_BELOW = 400.0  # stop trading completely once the account is down $100


def fetch_prices():
    import time
    import yfinance as yf
    data = {}
    for t in TICKERS:
        for attempt in range(3):  # Yahoo sometimes refuses a request; wait and try again
            d = yf.download(t, period="2y", interval="1d", auto_adjust=False, progress=False)
            if not d.empty:
                break
            time.sleep(30)
        if isinstance(d.columns, pd.MultiIndex):
            d.columns = d.columns.get_level_values(0)
        d = d[["Open", "High", "Low", "Close"]].dropna()
        d.index = pd.to_datetime(d.index).tz_localize(None)
        if d.empty:
            raise SystemExit(f"No price data downloaded for {t}")
        data[t] = d
    return data


def new_state(start):
    return dict(cash=bt.START_CASH, pos=None, pending=None, last_date=None, start=start,
                day_loss={}, halted=False, trades=[], equity=[])


def step(s, data, sig, day, cfg, halt=True):
    key = day.strftime("%Y-%m-%d")
    # 1. fill pending buy at today's open
    if s["pending"] and day in data[s["pending"]].index:
        t = s["pending"]
        px = float(data[t].loc[day, "Open"]) * (1 + bt.SLIP)
        s["pos"] = dict(t=t, date=key, sh=s["cash"] / px, cost=s["cash"], held=-1, entry_px=px,
                        tgt=px * (1 + cfg["target"]), stop=px * (1 - cfg["stop"]))
        s["cash"], s["pending"] = 0.0, None
    # 2. manage open trade
    p = s["pos"]
    if p and day in data[p["t"]].index:
        bar = data[p["t"]].loc[day]
        p["held"] += 1
        exit_px = None
        if bar["Open"] <= p["stop"]:
            exit_px, why = bar["Open"], "stop (gap)"
        elif bar["Low"] <= p["stop"]:
            exit_px, why = p["stop"], "stop"
        elif bar["Open"] >= p["tgt"]:
            exit_px, why = bar["Open"], "target (gap)"
        elif bar["High"] >= p["tgt"]:
            exit_px, why = p["tgt"], "target"
        elif p["held"] >= bt.MAX_HOLD:
            exit_px, why = bar["Close"], "time"
        if exit_px is not None:
            proceeds = p["sh"] * float(exit_px) * (1 - bt.SLIP)
            pnl = proceeds - p["cost"]
            s["cash"] += proceeds
            if pnl < 0:
                s["day_loss"][key] = s["day_loss"].get(key, 0) - pnl
            s["trades"].append(dict(ticker=p["t"], entry=p["date"], exit=key,
                                    entry_px=round(p["entry_px"], 2), exit_px=round(float(exit_px), 2),
                                    pnl=round(pnl, 2), ret=f"{pnl / p['cost']:.1%}", why=why))
            s["pos"] = None
    # 3. new signal at today's close -> buy at next open
    if s["pos"] is None and not s["halted"] and s["day_loss"].get(key, 0) < bt.DAILY_STOP:
        for t in TICKERS:
            if day in sig[t].index and bool(sig[t].loc[day]):
                s["pending"] = t
                break
    # record value
    p = s["pos"]
    value = s["cash"] + (p["sh"] * float(data[p["t"]]["Close"].asof(day)) if p else 0.0)
    s["equity"].append([key, round(value, 2)])
    if halt and value <= HALT_BELOW:
        s["halted"], s["pending"] = True, None
    s["last_date"] = key


def write_summary(states, data, folder, start):
    spy = data["SPY"]["Close"]
    spy = spy[spy.index >= pd.Timestamp(start)]
    lines = [f"# Paper trading (fake money, started {start} with $500)", "",
             f"Last updated with prices from **{spy.index[-1].date() if len(spy) else 'n/a'}**.", "",
             "| Strategy | Account value | Return | Trades | Win rate | Open trade | Buying next open |",
             "|---|---|---|---|---|---|---|"]
    for name, s in states.items():
        cfg = STRATEGIES[name]
        value = s["equity"][-1][1] if s["equity"] else bt.START_CASH
        tr = s["trades"]
        wins = sum(1 for x in tr if x["pnl"] > 0)
        p = s["pos"]
        open_txt = f"{p['t']} since {p['date']}" if p else "none"
        lines.append(f"| {cfg['label']} | ${value:,.2f} | {value / bt.START_CASH - 1:+.1%} | {len(tr)} | "
                     f"{(wins / len(tr)) if tr else 0:.0%} | {open_txt} | {s['pending'] or '-'} |"
                     + (" **HALTED (down $100)**" if s["halted"] else ""))
    if len(spy) > 1:
        lines.append(f"| Benchmark: buy SPY and hold | ${bt.START_CASH * spy.iloc[-1] / spy.iloc[0]:,.2f} | "
                     f"{spy.iloc[-1] / spy.iloc[0] - 1:+.1%} | 1 | - | SPY | - |")
    for name, s in states.items():
        lines += ["", f"## Recent trades: {STRATEGIES[name]['label']}", ""]
        if s["trades"]:
            lines += ["| Ticker | Bought | Sold | Buy $ | Sell $ | Profit | Return | Why sold |",
                      "|---|---|---|---|---|---|---|---|"]
            for x in s["trades"][-10:][::-1]:
                lines.append(f"| {x['ticker']} | {x['entry']} | {x['exit']} | {x['entry_px']} | {x['exit_px']} | "
                             f"${x['pnl']} | {x['ret']} | {x['why']} |")
        else:
            lines.append("No completed trades yet.")
    with open(os.path.join(folder, "summary.md"), "w") as f:
        f.write("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", help="use local CSV folder instead of downloading")
    ap.add_argument("--start", default=START_DATE)
    ap.add_argument("--state", default="paper")
    ap.add_argument("--no-halt", action="store_true")
    a = ap.parse_args()

    if a.csv:
        loaded = bt.load(a.csv)
        data = {t: loaded[t] for t in TICKERS}
    else:
        data = fetch_prices()
        # If run before today's close, drop today's unfinished price bar so it isn't treated as final
        now_ny = pd.Timestamp.now(tz="America/New_York")
        if now_ny.hour * 60 + now_ny.minute < 16 * 60 + 30:
            today = pd.Timestamp(now_ny.date())
            data = {t: d[d.index < today] for t, d in data.items()}
    os.makedirs(a.state, exist_ok=True)
    dates = sorted(set().union(*[d.index for d in data.values()]))
    states = {}
    for name, cfg in STRATEGIES.items():
        path = os.path.join(a.state, f"state_{name}.json")
        s = json.load(open(path)) if os.path.exists(path) else new_state(a.start)
        sig = {t: bt.signals(d, cfg["kind"]) for t, d in data.items()}
        if cfg.get("market"):  # only buy when SPY closes above its 200-day average
            spy = data["SPY"]["Close"]
            ok = spy > spy.rolling(200).mean()
            sig = {t: s & ok.reindex(s.index, fill_value=False) for t, s in sig.items()}
        for day in dates:
            if day < pd.Timestamp(s["start"]):
                continue
            if s["last_date"] and day <= pd.Timestamp(s["last_date"]):
                continue
            step(s, data, sig, day, cfg, halt=not a.no_halt)
        json.dump(s, open(path, "w"), indent=1)
        pd.DataFrame(s["trades"]).to_csv(os.path.join(a.state, f"trades_{name}.csv"), index=False)
        states[name] = s
    write_summary(states, data, a.state, a.start)
    print(open(os.path.join(a.state, "summary.md")).read())


if __name__ == "__main__":
    main()
