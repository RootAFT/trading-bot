# Trading Bot — Backtest (Step 1)

Tests simple swing-trading rules on 10 years of daily prices before any real money is used.

## Files
- `backtest.py` — the trading rules and the simulator
- `run_tests.py` — runs every rule variant and compares them with buy-and-hold
- `results.csv` — results from the Nov 2016 – Nov 2026 run
- `data/` — price files (not saved in the repo; download from nasdaq.com → Historical Quotes)

## Rules tested
- $500 account, one trade at a time, whole account per trade
- Sell at +5% profit, at the stop-loss (−3%, −5% or −10%), or after 5 trading days
- Entry ideas:
  - **dip**: price fell 3 days in a row while above its 200-day average
  - **momentum**: price closed at a new 20-day high
- Tickers: SPY + QQQ, or all 5 (SPY, QQQ, AAPL, MSFT, NVDA)
- Assumes 0.05% slippage each way; no taxes

## Key finding (Nov 2016 – Nov 2026)
No version beat simply holding the index:
- Buy QQQ and hold: $500 → $2,569
- Buy SPY and hold: $500 → $1,563
- Best bot (all 5, momentum, +5% / −3%): $500 → $1,094, with results swinging between $746 and $2,249 depending on tie-breaks

## How to run
```
pip install pandas
python run_tests.py
```
Put the price CSVs in `data/` named `SPY.csv`, `QQQ.csv`, `AAPL.csv`, `MSFT.csv` and `NVDA.csv`.

## Next steps
1. Paper trade the best version for about a month
2. Connect to Robinhood's agentic trading account only after that
