# 📈 Crypto Trend Analyzer

A lightweight, dependency-minimal Python CLI tool that fetches live **BTC/USDT** (or any Binance spot pair) daily candlestick data, computes **Simple Moving Average (SMA) crossovers**, and surfaces actionable **BUY / SELL / HOLD** signals — straight in your terminal.

> Built as a portfolio project demonstrating REST API integration, financial indicator implementation, clean architecture, and production-grade error handling in Python.

---

## ✨ Features

| Capability | Detail |
|---|---|
| **Live market data** | Pulls OHLCV candles from the Binance public REST API (no API key required) |
| **Dual SMA crossover** | Configurable short-window (default 7-day) vs. long-window (default 25-day) |
| **Signal generation** | Golden cross → **BUY**, Death cross → **SELL**, no crossover → **HOLD** |
| **CLI arguments** | Swap symbol, periods, and candle limit at runtime |
| **Robust error handling** | Network timeouts, HTTP errors, invalid symbols, and bad API responses are all caught gracefully |
| **Zero paid dependencies** | Only `requests` — no pandas, no TA-Lib, no API key |

---

## 📸 Sample Output

```
Fetching 100 daily candles for BTCUSDT …
========================================================================
  CRYPTO TREND ANALYZER  |  BTCUSDT  |  SMA7 × SMA25
========================================================================
  Date          Close (USDT)       SMA7      SMA25  Signal
------------------------------------------------------------------------
  2025-03-10       82,145.00   81,203.57  78,950.12  HOLD ⚪
  2025-03-11       84,302.00   82,011.43  79,488.32  BUY 🟢
  2025-03-12       83,900.00   82,900.14  79,891.20  HOLD ⚪
  ...
------------------------------------------------------------------------

  ► Latest signal  (2025-04-28): HOLD ⚪
    Close: $94,210.00   SMA7/25: 93,450.71 / 89,102.44

  Signal summary ── BUY: 3  SELL: 2  HOLD: 68
========================================================================
```

---

## 🚀 Quick Start

### 1 — Clone the repository
```bash
git clone https://github.com/your-username/crypto-trend-analyzer.git
cd crypto-trend-analyzer
```

### 2 — Create & activate a virtual environment *(recommended)*
```bash
python -m venv .venv
# macOS / Linux
source .venv/bin/activate
# Windows
.venv\Scripts\activate
```

### 3 — Install dependencies
```bash
pip install -r requirements.txt
```

### 4 — Run
```bash
python main.py
```

---

## ⚙️ CLI Options

```
usage: main.py [-h] [--symbol SYMBOL] [--short SHORT] [--long LONG] [--limit LIMIT]

options:
  -h, --help       show this help message and exit
  --symbol SYMBOL  Trading pair on Binance (default: BTCUSDT)
  --short  SHORT   Short SMA period in days (default: 7)
  --long   LONG    Long  SMA period in days (default: 25)
  --limit  LIMIT   Number of daily candles to fetch (default: 100, max: 1000)
```

### Examples

```bash
# Analyse Ethereum with default MA settings
python main.py --symbol ETHUSDT

# Use classic 50-day / 200-day "Golden Cross" settings for BTC
python main.py --short 50 --long 200 --limit 300

# Analyse Solana with a tighter short window
python main.py --symbol SOLUSDT --short 5 --long 20
```

---

## 🧠 How It Works

```
Binance API  ──►  fetch_klines()  ──►  [OHLCV candles]
                                              │
                              ┌───────────────┴───────────────┐
                    simple_moving_average(7)   simple_moving_average(25)
                              └───────────────┬───────────────┘
                                              │
                                    generate_signals()
                                              │
                                   BUY / SELL / HOLD
```

1. **Data ingestion** — `fetch_klines()` calls the [`GET /api/v3/klines`](https://binance-docs.github.io/apidocs/spot/en/#kline-candlestick-data) endpoint and parses the closing price from each candle.
2. **Indicator calculation** — `simple_moving_average()` computes a rolling arithmetic mean over the requested window. The first `period - 1` values are `None` (insufficient history).
3. **Signal logic** — `generate_signals()` detects crossovers between the short and long SMAs on consecutive candles:
   - `short_MA[t-1] ≤ long_MA[t-1]` **and** `short_MA[t] > long_MA[t]` → **BUY**
   - `short_MA[t-1] ≥ long_MA[t-1]` **and** `short_MA[t] < long_MA[t]` → **SELL**
   - Otherwise → **HOLD**

---

## 📁 Project Structure

```
crypto-trend-analyzer/
├── main.py           # Entry point — all logic in one readable file
├── requirements.txt  # Single runtime dependency (requests)
└── README.md
```

---

## 🔧 Requirements

- Python **3.10+**
- Internet access (Binance public API — no authentication required)

---

## 🗺️ Potential Improvements

- [ ] Add **EMA** (Exponential Moving Average) as an alternative to SMA
- [ ] Export signals to **CSV / JSON** for downstream analysis
- [ ] Integrate **RSI** or **MACD** as confirmation indicators
- [ ] Add a **matplotlib** chart that overlays price and MAs
- [ ] Build a **FastAPI** wrapper to expose signals as a REST endpoint
- [ ] Write **unit tests** with `pytest` and mock the Binance API responses

---

## ⚠️ Disclaimer

This tool is built for **educational and portfolio purposes only**. It does **not** constitute financial advice. Cryptocurrency markets are highly volatile — never trade based solely on automated signals.

---

## 📄 License

[MIT](LICENSE) — free to use, modify, and distribute.
