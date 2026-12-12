"""
Crypto Trend Analyzer
=====================
Fetches OHLCV candles from the Binance public API, calculates a short and a
long moving average (SMA or EMA) plus RSI, and prints BUY / SELL / HOLD
signals based on moving-average crossovers.

Usage:
    python main.py
    python main.py --symbol ETHUSDT --ma ema --short 12 --long 26
    python main.py --interval 4h --rsi-filter --csv signals.csv
"""

from __future__ import annotations

import argparse
import csv
import sys
from datetime import datetime, timezone

import requests


# ──────────────────────────────────────────────
# Configuration
# ──────────────────────────────────────────────
BINANCE_KLINES_URL = "https://api.binance.com/api/v3/klines"
DEFAULT_SYMBOL     = "BTCUSDT"
DEFAULT_INTERVAL   = "1d"
SUPPORTED_INTERVALS = ("15m", "1h", "4h", "1d", "1w")
DEFAULT_SHORT_MA   = 7
DEFAULT_LONG_MA    = 25
DEFAULT_RSI_PERIOD = 14
DEFAULT_LIMIT      = 100           # candles to fetch (Binance max: 1000)
DEFAULT_ROWS       = 30            # rows shown in the terminal table
RSI_OVERBOUGHT     = 70
RSI_OVERSOLD       = 30
REQUEST_TIMEOUT    = 10            # seconds

SIGNAL_ICONS = {"BUY": "🟢", "SELL": "🔴", "HOLD": "⚪"}


# ──────────────────────────────────────────────
# Data Fetching
# ──────────────────────────────────────────────
def fetch_klines(symbol: str, interval: str, limit: int) -> list[dict]:
    """
    Fetch candlestick (kline) data from the Binance REST API.

    Returns a list of dicts: { "timestamp": datetime, "close": float }

    Raises:
        ConnectionError / TimeoutError – network problems.
        ValueError   – invalid symbol or unexpected response.
        RuntimeError – any other HTTP error.
    """
    params = {"symbol": symbol.upper(), "interval": interval, "limit": limit}

    try:
        response = requests.get(BINANCE_KLINES_URL, params=params, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
    except requests.exceptions.ConnectionError:
        raise ConnectionError("Could not reach Binance API. Check your internet connection.")
    except requests.exceptions.Timeout:
        raise TimeoutError(f"Binance API did not respond within {REQUEST_TIMEOUT} seconds.")
    except requests.exceptions.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else "?"
        if status == 400:
            raise ValueError(
                f"Binance rejected the request (HTTP 400). "
                f"'{symbol}' may not be a valid trading pair."
            )
        raise RuntimeError(f"Binance API returned HTTP {status}: {exc}")

    try:
        raw = response.json()
    except ValueError as exc:
        raise ValueError("Binance returned a response that is not valid JSON.") from exc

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
    Simple Moving Average. Returns a list the same length as `closes`;
    the first (period - 1) values are None (not enough history).
    """
    if period < 1:
        raise ValueError(f"MA period must be >= 1, got {period}.")

    sma: list[float | None] = []
    window_sum = 0.0
    for i, price in enumerate(closes):
        window_sum += price
        if i >= period:
            window_sum -= closes[i - period]
        sma.append(window_sum / period if i >= period - 1 else None)
    return sma


def exponential_moving_average(closes: list[float], period: int) -> list[float | None]:
    """
    Exponential Moving Average, seeded with the SMA of the first `period`
    prices. The first (period - 1) values are None.
    """
    if period < 1:
        raise ValueError(f"MA period must be >= 1, got {period}.")

    ema: list[float | None] = [None] * len(closes)
    if len(closes) < period:
        return ema

    alpha = 2 / (period + 1)
    value = sum(closes[:period]) / period
    ema[period - 1] = value
    for i in range(period, len(closes)):
        value = alpha * closes[i] + (1 - alpha) * value
        ema[i] = value
    return ema


def relative_strength_index(closes: list[float], period: int = DEFAULT_RSI_PERIOD) -> list[float | None]:
    """
    RSI using Wilder's smoothing. Values range from 0 to 100; the first
    `period` values are None.
    """
    if period < 1:
        raise ValueError(f"RSI period must be >= 1, got {period}.")

    rsi: list[float | None] = [None] * len(closes)
    if len(closes) <= period:
        return rsi

    changes = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    avg_gain = sum(max(c, 0) for c in changes[:period]) / period
    avg_loss = sum(max(-c, 0) for c in changes[:period]) / period

    def to_rsi(gain: float, loss: float) -> float:
        if loss == 0:
            return 100.0 if gain > 0 else 50.0
        return 100 - 100 / (1 + gain / loss)

    rsi[period] = to_rsi(avg_gain, avg_loss)
    for i in range(period + 1, len(closes)):
        change = changes[i - 1]
        avg_gain = (avg_gain * (period - 1) + max(change, 0)) / period
        avg_loss = (avg_loss * (period - 1) + max(-change, 0)) / period
        rsi[i] = to_rsi(avg_gain, avg_loss)
    return rsi


MA_FUNCTIONS = {"sma": simple_moving_average, "ema": exponential_moving_average}


# ──────────────────────────────────────────────
# Signal Logic
# ──────────────────────────────────────────────
def generate_signals(
    candles:    list[dict],
    short_ma:   list[float | None],
    long_ma:    list[float | None],
    rsi:        list[float | None] | None = None,
    rsi_filter: bool = False,
) -> list[dict]:
    """
    Generate BUY / SELL / HOLD signals from moving-average crossovers.

        BUY  – short MA crosses ABOVE long MA (golden cross).
        SELL – short MA crosses BELOW long MA (death cross).
        HOLD – no crossover.

    With `rsi_filter=True` a BUY is ignored while RSI is overbought (> 70)
    and a SELL is ignored while RSI is oversold (< 30); such rows are
    marked HOLD with a note explaining why.
    """
    rsi = rsi or [None] * len(candles)
    signals = []

    for i in range(1, len(candles)):
        if None in (short_ma[i], long_ma[i], short_ma[i - 1], long_ma[i - 1]):
            continue

        prev_diff = short_ma[i - 1] - long_ma[i - 1]
        curr_diff = short_ma[i] - long_ma[i]

        if prev_diff <= 0 < curr_diff:
            action = "BUY"
        elif prev_diff >= 0 > curr_diff:
            action = "SELL"
        else:
            action = "HOLD"

        note = ""
        if rsi_filter and rsi[i] is not None:
            if action == "BUY" and rsi[i] > RSI_OVERBOUGHT:
                action, note = "HOLD", "buy skipped: RSI overbought"
            elif action == "SELL" and rsi[i] < RSI_OVERSOLD:
                action, note = "HOLD", "sell skipped: RSI oversold"

        signals.append({
            "timestamp": candles[i]["timestamp"],
            "close":     candles[i]["close"],
            "short_ma":  round(short_ma[i], 2),
            "long_ma":   round(long_ma[i], 2),
            "rsi":       round(rsi[i], 1) if rsi[i] is not None else None,
            "signal":    action,
            "note":      note,
        })

    return signals


def summarize(signals: list[dict]) -> dict[str, int]:
    """Count how many BUY / SELL / HOLD signals were produced."""
    counts = {"BUY": 0, "SELL": 0, "HOLD": 0}
    for s in signals:
        counts[s["signal"]] += 1
    return counts


# ──────────────────────────────────────────────
# Output
# ──────────────────────────────────────────────
def format_time(ts: datetime, interval: str) -> str:
    return ts.strftime("%Y-%m-%d" if interval in ("1d", "1w") else "%Y-%m-%d %H:%M")


def print_report(signals: list[dict], symbol: str, ma_type: str,
                 short_period: int, long_period: int, interval: str,
                 rows: int = DEFAULT_ROWS) -> None:
    short_label = f"{ma_type.upper()}{short_period}"
    long_label  = f"{ma_type.upper()}{long_period}"
    date_width  = 10 if interval in ("1d", "1w") else 16
    width = 76 + (date_width - 10)

    print("=" * width)
    print(f"  CRYPTO TREND ANALYZER  |  {symbol.upper()}  |  {interval}  |  {short_label} × {long_label}")
    print("=" * width)
    print(f"  {'Date':<{date_width}}  {'Close (USDT)':>14}  {short_label:>11}  "
          f"{long_label:>11}  {'RSI':>5}  Signal")
    print("-" * width)

    for row in signals[-rows:]:
        rsi_text = f"{row['rsi']:.1f}" if row["rsi"] is not None else "—"
        note = f"  ({row['note']})" if row["note"] else ""
        print(f"  {format_time(row['timestamp'], interval):<{date_width}}  "
              f"{row['close']:>14,.2f}  {row['short_ma']:>11,.2f}  {row['long_ma']:>11,.2f}  "
              f"{rsi_text:>5}  {row['signal']} {SIGNAL_ICONS[row['signal']]}{note}")

    print("-" * width)
    latest = signals[-1]
    print(f"\n  ► Latest signal ({format_time(latest['timestamp'], interval)}): "
          f"{latest['signal']} {SIGNAL_ICONS[latest['signal']]}")
    print(f"    Close: ${latest['close']:,.2f}   "
          f"{short_label}/{long_label}: {latest['short_ma']:,.2f} / {latest['long_ma']:,.2f}"
          + (f"   RSI: {latest['rsi']:.1f}" if latest["rsi"] is not None else ""))

    counts = summarize(signals)
    print(f"\n  Signal summary ── BUY: {counts['BUY']}  SELL: {counts['SELL']}  HOLD: {counts['HOLD']}")
    print("=" * width)


def export_csv(signals: list[dict], path: str) -> None:
    """Write every signal row to a CSV file."""
    fields = ["timestamp", "close", "short_ma", "long_ma", "rsi", "signal", "note"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in signals:
            writer.writerow({**row, "timestamp": row["timestamp"].isoformat()})


# ──────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────
def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Crypto Trend Analyzer – moving-average crossover signals from Binance data."
    )
    parser.add_argument("--symbol", default=DEFAULT_SYMBOL,
                        help=f"Trading pair (default: {DEFAULT_SYMBOL})")
    parser.add_argument("--interval", default=DEFAULT_INTERVAL, choices=SUPPORTED_INTERVALS,
                        help=f"Candle interval (default: {DEFAULT_INTERVAL})")
    parser.add_argument("--ma", default="sma", choices=sorted(MA_FUNCTIONS),
                        help="Moving-average type (default: sma)")
    parser.add_argument("--short", type=int, default=DEFAULT_SHORT_MA,
                        help=f"Short MA period (default: {DEFAULT_SHORT_MA})")
    parser.add_argument("--long", type=int, default=DEFAULT_LONG_MA,
                        help=f"Long MA period (default: {DEFAULT_LONG_MA})")
    parser.add_argument("--rsi-period", type=int, default=DEFAULT_RSI_PERIOD,
                        help=f"RSI period (default: {DEFAULT_RSI_PERIOD})")
    parser.add_argument("--rsi-filter", action="store_true",
                        help="Skip BUY when RSI > 70 and SELL when RSI < 30")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT,
                        help=f"Number of candles to fetch, max 1000 (default: {DEFAULT_LIMIT})")
    parser.add_argument("--rows", type=int, default=DEFAULT_ROWS,
                        help=f"Rows to show in the table (default: {DEFAULT_ROWS})")
    parser.add_argument("--csv", metavar="PATH",
                        help="Also save all signals to a CSV file")
    return parser.parse_args(argv)


def validate_args(args: argparse.Namespace) -> str | None:
    """Return an error message if the arguments don't make sense, else None."""
    if args.short < 1 or args.long < 1 or args.rsi_period < 1:
        return "MA and RSI periods must be positive numbers."
    if args.short >= args.long:
        return f"--short ({args.short}) must be less than --long ({args.long})."
    if not 1 <= args.limit <= 1000:
        return "--limit must be between 1 and 1000."
    if args.limit <= args.long:
        return f"--limit ({args.limit}) must be greater than --long ({args.long})."
    if args.rows < 1:
        return "--rows must be at least 1."
    return None


# ──────────────────────────────────────────────
# Entry Point
# ──────────────────────────────────────────────
def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    error = validate_args(args)
    if error:
        print(f"[ERROR] {error}")
        return 1

    print(f"\nFetching {args.limit} × {args.interval} candles for {args.symbol.upper()} …")

    try:
        candles = fetch_klines(args.symbol, args.interval, args.limit)
    except (ConnectionError, TimeoutError, ValueError, RuntimeError) as exc:
        print(f"\n[ERROR] {exc}")
        return 1

    closes   = [c["close"] for c in candles]
    ma_func  = MA_FUNCTIONS[args.ma]
    short_ma = ma_func(closes, args.short)
    long_ma  = ma_func(closes, args.long)
    rsi      = relative_strength_index(closes, args.rsi_period)
    signals  = generate_signals(candles, short_ma, long_ma, rsi, args.rsi_filter)

    if not signals:
        print("[WARNING] Not enough data to generate signals.")
        return 0

    print_report(signals, args.symbol, args.ma, args.short, args.long, args.interval, args.rows)

    if args.csv:
        try:
            export_csv(signals, args.csv)
        except OSError as exc:
            print(f"[ERROR] Could not write CSV: {exc}")
            return 1
        print(f"\n  Saved {len(signals)} rows to {args.csv}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
