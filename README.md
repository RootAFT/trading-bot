# Trading Bot — Backtest (Step 1)

Tests simple swing-trading rules on 10 years of daily prices before any real money is used.

## Files
- `backtest.py` — the trading rules and the simulator
- `run_tests.py` — runs every rule variant and compares them with buy-and-hold
- `results.csv` — results from the Nov 2016 – Nov 2026 run
- `paper_trade.py` — the paper trader (fake money, live prices)
- `paper/` — paper trading results, updated every weekday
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

## Paper trading (step 2), started 2026-11-23
`paper_trade.py` runs two strategies on live daily prices with fake money ($500 each):
- **Best overall:** momentum, +5% / −3%, all 5 tickers
- **Fastest recently:** buy the dip, +5% / −5%, all 5 tickers
- **Dip + market filter:** same as above, but only buys when SPY is above its 200-day average (added 2026-12-23)

GitHub runs it automatically every weekday after the market closes
(`.github/workflows/paper-trade.yml`) and saves the results in `paper/`.
**Open `paper/summary.md` to see how it is doing.** Trading stops completely if an account falls to $400.

To run it by hand: GitHub → Actions → Paper trade → Run workflow.

## Extra rules tested (2026-12-23)
`filters.py` tested three extra rules on 10 years of data (results in `filter_results.csv`):
- **Market filter** (only buy when SPY is above its 200-day average): helped buy-the-dip ($839 → $988, worst drop -28% → -20%) but hurt momentum ($1,094 → $851)
- **Cooldown** (no rebuying a stock within 14 days): no help
- **Earnings blackout** (skip AAPL/MSFT/NVDA before earnings, approximate dates): mixed, not reliable
Only "Dip + market filter" was added to paper trading, replayed from 2026-11-23.

## "Small dips, small gains" tested (2026-12-23)
`small_moves.py` tested buying small dips in an uptrend (SPY above its 50-day average) with small targets
(+1.5% to +3%), stops of -2% or -3% and a 3-day limit; in a downtrend it either sat in cash or bought a
simulated inverse S&P 500 fund. Results in `small_moves_results.csv`.
**All 24 versions lost money** over 10 years (best: $500 → $498). The edge per trade was about the same
size as trading costs, and the inverse fund lost money in every version. Not added to paper trading.

## Next step
After 3–4 weeks of paper trading, decide whether to connect Robinhood's agentic trading account.
