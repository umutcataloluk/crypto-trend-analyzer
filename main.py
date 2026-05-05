"""
Crypto Trend Analyzer
=====================
Fetches BTC/USDT daily OHLCV data from the Binance public API,
calculates 7-day and 25-day Simple Moving Averages (SMA), and
prints actionable BUY / SELL / HOLD signals based on MA crossovers.

Usage:
    python main.py
    python main.py --symbol ETHUSDT --short 10 --long 50 --limit 100
"""

import argparse
import sys
from datetime import datetime, timezone

import requests


# ──────────────────────────────────────────────
# Configuration
# ──────────────────────────────────────────────
BINANCE_KLINES_URL = "https://api.binance.com/api/v3/klines"
DEFAULT_SYMBOL     = "BTCUSDT"
DEFAULT_INTERVAL   = "1d"          # daily candles
DEFAULT_SHORT_MA   = 7
DEFAULT_LONG_MA    = 25
DEFAULT_LIMIT      = 100           # candles to fetch  (max 1000)
REQUEST_TIMEOUT    = 10            # seconds


# ──────────────────────────────────────────────
# Data Fetching
# ──────────────────────────────────────────────
def fetch_klines(symbol: str, interval: str, limit: int) -> list[dict]:
    """
    Fetch candlestick (kline) data from Binance REST API.

    Returns a list of dicts, each representing one candle:
        { "timestamp": datetime, "close": float }

    Raises:
        requests.exceptions.RequestException – on network / HTTP errors.
        ValueError – if the API returns unexpected data.
    """
    params = {"symbol": symbol.upper(), "interval": interval, "limit": limit}

    try:
        response = requests.get(BINANCE_KLINES_URL, params=params, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
    except requests.exceptions.ConnectionError:
        raise ConnectionError(
            "Could not reach Binance API. Check your internet connection."
        )
    except requests.exceptions.Timeout:
        raise TimeoutError(
            f"Binance API did not respond within {REQUEST_TIMEOUT} seconds."
        )
    except requests.exceptions.HTTPError as exc:
        status = exc.response.status_code
        if status == 400:
            raise ValueError(
                f"Binance rejected the request (HTTP 400). "
                f"'{symbol}' may not be a valid trading pair."
            )
        raise RuntimeError(f"Binance API returned HTTP {status}: {exc}")

    raw = response.json()

    if not isinstance(raw, list) or len(raw) == 0:
        raise ValueError(f"No kline data returned for symbol '{symbol}'.")

    candles = []
    for row in raw:
        # Binance kline format: [open_time, open, high, low, close, ...]
        try:
            ts    = datetime.fromtimestamp(row[0] / 1000, tz=timezone.utc)
            close = float(row[4])
        except (IndexError, TypeError, ValueError) as exc:
            raise ValueError(f"Unexpected kline format from Binance: {exc}") from exc
        candles.append({"timestamp": ts, "close": close})

    return candles


# ──────────────────────────────────────────────
# Technical Indicators
# ──────────────────────────────────────────────
def simple_moving_average(closes: list[float], period: int) -> list[float | None]:
    """
    Compute Simple Moving Average for a list of closing prices.

    Returns a list of the same length; the first (period - 1) values are None
    because there is insufficient history to compute the average.
    """
    if period < 1:
        raise ValueError(f"MA period must be >= 1, got {period}.")

    sma = []
    for i, _ in enumerate(closes):
        if i < period - 1:
            sma.append(None)
        else:
            window = closes[i - period + 1 : i + 1]
            sma.append(sum(window) / period)
    return sma


def generate_signals(
    candles:  list[dict],
    short_ma: list[float | None],
    long_ma:  list[float | None],
) -> list[dict]:
    """
    Generate BUY / SELL / HOLD signals from MA crossover logic.

    Signal rules:
        BUY  – short MA crosses ABOVE long MA (golden cross).
        SELL – short MA crosses BELOW long MA (death cross).
        HOLD – no crossover; short MA stays above or below long MA.
    """
    signals = []

    for i in range(1, len(candles)):
        if short_ma[i] is None or long_ma[i] is None:
            continue
        if short_ma[i - 1] is None or long_ma[i - 1] is None:
            continue

        prev_diff = short_ma[i - 1] - long_ma[i - 1]
        curr_diff = short_ma[i]     - long_ma[i]

        if prev_diff <= 0 and curr_diff > 0:
            action = "BUY 🟢"
        elif prev_diff >= 0 and curr_diff < 0:
            action = "SELL 🔴"
        else:
            action = "HOLD ⚪"

        signals.append({
            "date":     candles[i]["timestamp"].strftime("%Y-%m-%d"),
            "close":    candles[i]["close"],
            "short_ma": round(short_ma[i], 2),
            "long_ma":  round(long_ma[i], 2),
            "signal":   action,
        })

    return signals


# ──────────────────────────────────────────────
# Display
# ──────────────────────────────────────────────
def print_header(symbol: str, short_period: int, long_period: int) -> None:
    width = 72
    print("=" * width)
    print(f"  CRYPTO TREND ANALYZER  |  {symbol}  |  SMA{short_period} × SMA{long_period}")
    print("=" * width)
    print(
        f"  {'Date':<12}  {'Close (USDT)':>14}  "
        f"{'SMA' + str(short_period):>10}  {'SMA' + str(long_period):>10}  Signal"
    )
    print("-" * width)


def print_signals(signals: list[dict], last_n: int = 30) -> None:
    """Print the most recent `last_n` rows, then highlight the latest signal."""
    recent = signals[-last_n:]
    for row in recent:
        print(
            f"  {row['date']:<12}  {row['close']:>14,.2f}  "
            f"{row['short_ma']:>10,.2f}  {row['long_ma']:>10,.2f}  {row['signal']}"
        )

    print("-" * 72)
    latest = signals[-1]
    print(f"\n  ► Latest signal  ({latest['date']}): {latest['signal']}")
    print(f"    Close: ${latest['close']:,.2f}   "
          f"SMA{len([s for s in signals if s['short_ma']])}short/long: "
          f"{latest['short_ma']:,.2f} / {latest['long_ma']:,.2f}")


def count_signals(signals: list[dict]) -> None:
    buys  = sum(1 for s in signals if "BUY"  in s["signal"])
    sells = sum(1 for s in signals if "SELL" in s["signal"])
    holds = sum(1 for s in signals if "HOLD" in s["signal"])
    print(f"\n  Signal summary ── BUY: {buys}  SELL: {sells}  HOLD: {holds}")
    print("=" * 72)


# ──────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Crypto Trend Analyzer – BTC/USDT MA crossover signals."
    )
    parser.add_argument("--symbol", default=DEFAULT_SYMBOL,
                        help=f"Trading pair (default: {DEFAULT_SYMBOL})")
    parser.add_argument("--short",  type=int, default=DEFAULT_SHORT_MA,
                        help=f"Short MA period (default: {DEFAULT_SHORT_MA})")
    parser.add_argument("--long",   type=int, default=DEFAULT_LONG_MA,
                        help=f"Long MA period  (default: {DEFAULT_LONG_MA})")
    parser.add_argument("--limit",  type=int, default=DEFAULT_LIMIT,
                        help=f"Number of candles to fetch (default: {DEFAULT_LIMIT})")
    return parser.parse_args()


# ──────────────────────────────────────────────
# Entry Point
# ──────────────────────────────────────────────
def main() -> None:
    args = parse_args()

    if args.short >= args.long:
        print(f"[ERROR] --short ({args.short}) must be less than --long ({args.long}).")
        sys.exit(1)

    if args.limit < args.long:
        print(
            f"[ERROR] --limit ({args.limit}) must be >= --long ({args.long}) "
            "to compute the long MA."
        )
        sys.exit(1)

    print(f"\nFetching {args.limit} daily candles for {args.symbol} …")

    try:
        candles = fetch_klines(args.symbol, DEFAULT_INTERVAL, args.limit)
    except (ConnectionError, TimeoutError, ValueError, RuntimeError) as exc:
        print(f"\n[ERROR] {exc}")
        sys.exit(1)

    closes    = [c["close"] for c in candles]
    short_ma  = simple_moving_average(closes, args.short)
    long_ma   = simple_moving_average(closes, args.long)
    signals   = generate_signals(candles, short_ma, long_ma)

    if not signals:
        print("[WARNING] Not enough data to generate signals.")
        sys.exit(0)

    print_header(args.symbol, args.short, args.long)
    print_signals(signals)
    count_signals(signals)


if __name__ == "__main__":
    main()
