# 📈 Crypto Trend Analyzer

A lightweight Python CLI tool that fetches live candlestick data for **any Binance spot pair**, computes **moving-average crossovers (SMA or EMA)** and **RSI**, and prints **BUY / SELL / HOLD** signals straight in your terminal. Results can also be exported to CSV.

> Built as a portfolio project demonstrating REST API integration, technical-indicator implementation from scratch, a clean CLI, error handling and unit testing in Python.

---

## ✨ Features

| Capability | Detail |
|---|---|
| **Live market data** | Pulls candles from the Binance public REST API (no API key required) |
| **SMA or EMA** | Choose the moving-average type with `--ma sma` or `--ma ema` |
| **Configurable crossover** | Short window (default 7) vs. long window (default 25) |
| **RSI indicator** | Wilder's RSI (default 14) shown for every row |
| **RSI filter** | `--rsi-filter` skips BUY signals when RSI > 70 and SELL signals when RSI < 30 |
| **Multiple timeframes** | `15m`, `1h`, `4h`, `1d`, `1w` candles |
| **CSV export** | Save every signal row with `--csv signals.csv` |
| **Robust error handling** | Network timeouts, HTTP errors, invalid symbols and bad responses are caught gracefully |
| **Tested** | 25 unit tests; the Binance API is mocked, so tests run offline |
| **Minimal dependencies** | Only `requests`: indicators are implemented by hand, no pandas or TA-Lib |

---

## 📸 Sample Output

```
Fetching 100 × 1d candles for BTCUSDT …
============================================================================
  CRYPTO TREND ANALYZER  |  BTCUSDT  |  1d  |  SMA7 × SMA25
============================================================================
  Date          Close (USDT)         SMA7        SMA25    RSI  Signal
----------------------------------------------------------------------------
  2026-12-09       50,433.05    47,578.54    57,336.63   34.5  HOLD ⚪
  2026-12-10       46,920.25    46,730.98    56,599.40   30.0  HOLD ⚪
  2026-12-11       46,962.88    46,939.97    55,882.60   30.1  HOLD ⚪
  2026-12-12       47,713.79    47,602.12    55,193.26   32.3  HOLD ⚪
----------------------------------------------------------------------------

  ► Latest signal (2026-12-12): HOLD ⚪
    Close: $47,713.79   SMA7/SMA25: 47,602.12 / 55,193.26   RSI: 32.3

  Signal summary ── BUY: 0  SELL: 1  HOLD: 74
============================================================================
```

---

## 🚀 Quick Start

```bash
git clone https://github.com/umutcataloluk/crypto-trend-analyzer.git
cd crypto-trend-analyzer

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -r requirements.txt
python main.py
```

---

## ⚙️ CLI Options

| Option | Default | Description |
|---|---|---|
| `--symbol` | `BTCUSDT` | Binance trading pair |
| `--interval` | `1d` | Candle size: `15m`, `1h`, `4h`, `1d`, `1w` |
| `--ma` | `sma` | Moving-average type: `sma` or `ema` |
| `--short` | `7` | Short MA period |
| `--long` | `25` | Long MA period |
| `--rsi-period` | `14` | RSI period |
| `--rsi-filter` | off | Skip BUY when RSI > 70, skip SELL when RSI < 30 |
| `--limit` | `100` | Candles to fetch (max 1000) |
| `--rows` | `30` | Rows shown in the table |
| `--csv PATH` | none | Also save all signals to a CSV file |

### Examples

```bash
# Ethereum with default settings
python main.py --symbol ETHUSDT

# Classic 50 / 200-day "Golden Cross" for BTC
python main.py --short 50 --long 200 --limit 300

# MACD-style EMA 12 / 26 on 4-hour candles, filtered by RSI, saved to CSV
python main.py --interval 4h --ma ema --short 12 --long 26 --rsi-filter --csv signals.csv
```

---

## 🧠 How It Works

```
Binance API ──► fetch_klines() ──► closing prices
                                        │
              ┌─────────────────────────┼─────────────────────────┐
        short MA (SMA/EMA)        long MA (SMA/EMA)       relative_strength_index()
              └─────────────────────────┼─────────────────────────┘
                                        │
                               generate_signals()
                                        │
                     BUY / SELL / HOLD  ──►  terminal table  /  CSV
```

1. **Data ingestion.** `fetch_klines()` calls [`GET /api/v3/klines`](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints#klinecandlestick-data) and keeps the timestamp and closing price of each candle.
2. **Indicators.**
   - **SMA:** rolling arithmetic mean over the window.
   - **EMA:** seeded with the SMA of the first window, then `EMA = α·price + (1−α)·EMA_prev`, where `α = 2 / (period + 1)`.
   - **RSI:** Wilder's smoothed average gain / average loss, scaled to 0–100.
3. **Signal logic.** `generate_signals()` compares the two MAs on consecutive candles:
   - short MA crosses **above** the long MA → **BUY** (golden cross)
   - short MA crosses **below** the long MA → **SELL** (death cross)
   - otherwise → **HOLD**
   - With `--rsi-filter`, a crossover that happens while RSI is overbought or oversold is turned into HOLD, with a note explaining why.

---

## 🧪 Running the Tests

```bash
python -m unittest discover -s tests -v
```

The tests cover every indicator, the crossover and RSI-filter logic, API error handling (with a mocked Binance API) and an end-to-end CLI run with CSV export.

---

## 📁 Project Structure

```
crypto-trend-analyzer/
├── main.py            # Data fetching, indicators, signals, CLI
├── tests/
│   └── test_main.py   # Unit tests (unittest, no network needed)
├── requirements.txt   # Single runtime dependency (requests)
├── LICENSE
└── README.md
```

---

## 🗺️ Possible Improvements

- [ ] MACD indicator with a signal line
- [ ] Back-testing: simulate the strategy's profit over the fetched history
- [ ] A matplotlib chart that overlays price, MAs and signals
- [ ] A FastAPI wrapper to serve signals as a REST endpoint

---

## ⚠️ Disclaimer

This tool is built for **educational and portfolio purposes only** and is **not** financial advice. Cryptocurrency markets are highly volatile, so never trade based solely on automated signals.

---

## 📄 License

[MIT](LICENSE)
