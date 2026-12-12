"""Unit tests for the Crypto Trend Analyzer. Run with: python -m unittest -v"""

import csv
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main  # noqa: E402


def make_candles(closes):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return [{"timestamp": start + timedelta(days=i), "close": c} for i, c in enumerate(closes)]


class MovingAverageTests(unittest.TestCase):
    def test_sma_values(self):
        self.assertEqual(main.simple_moving_average([1, 2, 3, 4, 5], 3), [None, None, 2.0, 3.0, 4.0])

    def test_sma_period_one_returns_prices(self):
        self.assertEqual(main.simple_moving_average([5, 7], 1), [5.0, 7.0])

    def test_ema_seeded_with_sma(self):
        ema = main.exponential_moving_average([1, 2, 3, 4, 5], 3)
        self.assertEqual(ema[:2], [None, None])
        self.assertAlmostEqual(ema[2], 2.0)    # SMA of 1, 2, 3
        self.assertAlmostEqual(ema[3], 3.0)    # 0.5 * 4 + 0.5 * 2
        self.assertAlmostEqual(ema[4], 4.0)

    def test_ema_shorter_than_period(self):
        self.assertEqual(main.exponential_moving_average([1, 2], 5), [None, None])

    def test_invalid_period(self):
        with self.assertRaises(ValueError):
            main.simple_moving_average([1, 2], 0)
        with self.assertRaises(ValueError):
            main.exponential_moving_average([1, 2], 0)


class RsiTests(unittest.TestCase):
    def test_only_rising_prices_give_100(self):
        rsi = main.relative_strength_index(list(range(1, 20)), 14)
        self.assertEqual(rsi[:14], [None] * 14)
        self.assertEqual(rsi[14], 100.0)

    def test_only_falling_prices_give_0(self):
        rsi = main.relative_strength_index(list(range(20, 0, -1)), 14)
        self.assertEqual(rsi[-1], 0.0)

    def test_flat_prices_give_50(self):
        self.assertEqual(main.relative_strength_index([10] * 20, 14)[-1], 50.0)

    def test_values_stay_in_range(self):
        closes = [100, 102, 101, 105, 103, 99, 98, 104, 110, 107, 106, 111, 108, 112, 109, 115, 113]
        for value in main.relative_strength_index(closes, 5):
            if value is not None:
                self.assertTrue(0 <= value <= 100)


class SignalTests(unittest.TestCase):
    def setUp(self):
        self.candles = make_candles([10, 10, 10, 10])

    def test_golden_cross_is_buy(self):
        signals = main.generate_signals(self.candles, [1, 1, 3, 3], [2, 2, 2, 2])
        self.assertEqual([s["signal"] for s in signals], ["HOLD", "BUY", "HOLD"])

    def test_death_cross_is_sell(self):
        signals = main.generate_signals(self.candles, [3, 3, 1, 1], [2, 2, 2, 2])
        self.assertEqual([s["signal"] for s in signals], ["HOLD", "SELL", "HOLD"])

    def test_rows_without_ma_are_skipped(self):
        signals = main.generate_signals(self.candles, [None, None, 1, 3], [None, 2, 2, 2])
        self.assertEqual(len(signals), 1)
        self.assertEqual(signals[0]["signal"], "BUY")

    def test_rsi_filter_blocks_overbought_buy(self):
        rsi = [None, 50, 85, 60]
        signals = main.generate_signals(self.candles, [1, 1, 3, 3], [2, 2, 2, 2], rsi, rsi_filter=True)
        self.assertEqual(signals[1]["signal"], "HOLD")
        self.assertIn("overbought", signals[1]["note"])

    def test_rsi_filter_blocks_oversold_sell(self):
        rsi = [None, 50, 20, 40]
        signals = main.generate_signals(self.candles, [3, 3, 1, 1], [2, 2, 2, 2], rsi, rsi_filter=True)
        self.assertEqual(signals[1]["signal"], "HOLD")
        self.assertIn("oversold", signals[1]["note"])

    def test_rsi_without_filter_keeps_signal(self):
        rsi = [None, 50, 85, 60]
        signals = main.generate_signals(self.candles, [1, 1, 3, 3], [2, 2, 2, 2], rsi)
        self.assertEqual(signals[1]["signal"], "BUY")
        self.assertEqual(signals[1]["rsi"], 85)

    def test_summarize(self):
        signals = main.generate_signals(self.candles, [1, 1, 3, 3], [2, 2, 2, 2])
        self.assertEqual(main.summarize(signals), {"BUY": 1, "SELL": 0, "HOLD": 2})


class FetchKlinesTests(unittest.TestCase):
    def fake_response(self, payload, status=200):
        response = mock.Mock(status_code=status)
        response.json.return_value = payload
        if status >= 400:
            error = requests.exceptions.HTTPError(response=response)
            response.raise_for_status.side_effect = error
        return response

    @mock.patch("main.requests.get")
    def test_parses_candles(self, get):
        get.return_value = self.fake_response([[1767225600000, "1", "2", "0.5", "1.5", "10"]])
        candles = main.fetch_klines("btcusdt", "1d", 1)
        self.assertEqual(candles[0]["close"], 1.5)
        self.assertEqual(candles[0]["timestamp"].year, 2026)
        self.assertEqual(get.call_args.kwargs["params"]["symbol"], "BTCUSDT")

    @mock.patch("main.requests.get")
    def test_bad_symbol_raises_value_error(self, get):
        get.return_value = self.fake_response({"msg": "Invalid symbol."}, status=400)
        with self.assertRaises(ValueError):
            main.fetch_klines("NOPE", "1d", 10)

    @mock.patch("main.requests.get")
    def test_server_error_raises_runtime_error(self, get):
        get.return_value = self.fake_response({}, status=503)
        with self.assertRaises(RuntimeError):
            main.fetch_klines("BTCUSDT", "1d", 10)

    @mock.patch("main.requests.get", side_effect=requests.exceptions.ConnectionError)
    def test_no_internet(self, _get):
        with self.assertRaises(ConnectionError):
            main.fetch_klines("BTCUSDT", "1d", 10)

    @mock.patch("main.requests.get")
    def test_empty_response(self, get):
        get.return_value = self.fake_response([])
        with self.assertRaises(ValueError):
            main.fetch_klines("BTCUSDT", "1d", 10)


class CliTests(unittest.TestCase):
    def test_short_must_be_less_than_long(self):
        args = main.parse_args(["--short", "30", "--long", "20"])
        self.assertIn("--short", main.validate_args(args))

    def test_limit_must_exceed_long(self):
        args = main.parse_args(["--long", "50", "--limit", "40"])
        self.assertIn("--limit", main.validate_args(args))

    def test_defaults_are_valid(self):
        self.assertIsNone(main.validate_args(main.parse_args([])))

    @mock.patch("main.fetch_klines")
    def test_full_run_writes_csv(self, fetch):
        closes = [100 + (i % 10) * (1 if i < 40 else -1) + i * 0.5 for i in range(80)]
        fetch.return_value = make_candles(closes)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "out.csv")
            with mock.patch("sys.stdout"):
                code = main.main(["--limit", "80", "--csv", path])
            self.assertEqual(code, 0)
            with open(path, encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
        self.assertTrue(rows)
        self.assertEqual(set(rows[0]), {"timestamp", "close", "short_ma", "long_ma", "rsi", "signal", "note"})


if __name__ == "__main__":
    unittest.main()
