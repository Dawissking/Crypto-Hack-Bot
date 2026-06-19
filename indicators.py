"""
Technical indicators module for the crypto trading bot.
Calculates various technical indicators used by trading strategies.
"""
import math
from typing import List, Dict, Optional
from statistics import mean, stdev


def calculate_sma(data: List[float], period: int) -> List[float]:
    """Calculate Simple Moving Average."""
    if len(data) < period:
        return []

    sma = []
    for i in range(period - 1, len(data)):
        avg = sum(data[i - period + 1:i + 1]) / period
        sma.append(round(avg, 8))
    return sma


def calculate_ema(data: List[float], period: int) -> List[float]:
    """Calculate Exponential Moving Average."""
    if len(data) < period:
        return []

    multiplier = 2 / (period + 1)
    ema = [round(sum(data[:period]) / period, 8)]

    for i in range(period, len(data)):
        ema_val = (data[i] - ema[-1]) * multiplier + ema[-1]
        ema.append(round(ema_val, 8))

    return ema


def calculate_rsi(data: List[float], period: int = 14) -> List[float]:
    """Calculate Relative Strength Index."""
    if len(data) < period + 1:
        return []

    rsi_values = []
    gains = []
    losses = []

    for i in range(1, len(data)):
        change = data[i] - data[i - 1]
        gains.append(max(change, 0))
        losses.append(abs(min(change, 0)))

    for i in range(period, len(gains)):
        avg_gain = sum(gains[i - period:i]) / period
        avg_loss = sum(losses[i - period:i]) / period

        if avg_loss == 0:
            rsi = 100
        else:
            rs = avg_gain / avg_loss
            rsi = 100 - (100 / (1 + rs))

        rsi_values.append(round(rsi, 2))

    return rsi_values


def calculate_macd(data: List[float], fast: int = 12, slow: int = 26,
                   signal: int = 9) -> Dict[str, List[float]]:
    """Calculate MACD (Moving Average Convergence Divergence)."""
    ema_fast = calculate_ema(data, fast)
    ema_slow = calculate_ema(data, slow)

    if not ema_fast or not ema_slow:
        return {"macd_line": [], "signal_line": [], "histogram": []}

    min_len = min(len(ema_fast), len(ema_slow))
    offset = len(ema_slow) - len(ema_fast)

    macd_line = []
    for i in range(min_len):
        macd_val = ema_fast[i] - ema_slow[offset + i]
        macd_line.append(round(macd_val, 8))

    signal_line = calculate_ema(macd_line, signal)

    if not signal_line:
        return {"macd_line": macd_line, "signal_line": [], "histogram": []}

    histogram = []
    sig_offset = len(macd_line) - len(signal_line)
    for i in range(len(signal_line)):
        hist_val = macd_line[sig_offset + i] - signal_line[i]
        histogram.append(round(hist_val, 8))

    return {"macd_line": macd_line, "signal_line": signal_line, "histogram": histogram}


def calculate_bollinger_bands(data: List[float], period: int = 20,
                              std_dev: float = 2.0) -> Dict[str, List[float]]:
    """Calculate Bollinger Bands."""
    if len(data) < period:
        return {"upper": [], "middle": [], "lower": []}

    upper = []
    middle = []
    lower = []
    sma = calculate_sma(data, period)

    for i in range(len(sma)):
        idx = period + i - 1
        window = data[idx - period + 1:idx + 1]

        if len(window) >= 2:
            std = stdev(window)
            middle_val = sma[i]
            upper_val = middle_val + (std_dev * std)
            lower_val = middle_val - (std_dev * std)

            upper.append(round(upper_val, 8))
            middle.append(round(middle_val, 8))
            lower.append(round(lower_val, 8))

    return {"upper": upper, "middle": middle, "lower": lower}


def calculate_atr(highs: List[float], lows: List[float], closes: List[float],
                  period: int = 14) -> List[float]:
    """Calculate Average True Range."""
    if len(closes) < period + 1:
        return []

    true_ranges = []
    for i in range(1, len(closes)):
        tr1 = highs[i] - lows[i]
        tr2 = abs(highs[i] - closes[i - 1])
        tr3 = abs(lows[i] - closes[i - 1])
        true_ranges.append(max(tr1, tr2, tr3))

    atr = []
    if len(true_ranges) >= period:
        atr.append(sum(true_ranges[:period]) / period)
        for i in range(period, len(true_ranges)):
            atr_val = (atr[-1] * (period - 1) + true_ranges[i]) / period
            atr.append(round(atr_val, 8))

    return atr


def calculate_stochastic(highs: List[float], lows: List[float], closes: List[float],
                        k_period: int = 14, d_period: int = 3) -> Dict[str, List[float]]:
    """Calculate Stochastic Oscillator (%K and %D)."""
    if len(closes) < k_period:
        return {"k": [], "d": []}

    k_values = []
    for i in range(k_period - 1, len(closes)):
        high_max = max(highs[i - k_period + 1:i + 1])
        low_min = min(lows[i - k_period + 1:i + 1])

        if high_max == low_min:
            k = 50
        else:
            k = ((closes[i] - low_min) / (high_max - low_min)) * 100

        k_values.append(round(k, 2))

    d_values = calculate_sma(k_values, d_period) if len(k_values) >= d_period else []
    return {"k": k_values, "d": d_values}


def calculate_volume_profile(volumes: List[float], closes: List[float],
                             num_levels: int = 10) -> Dict[float, float]:
    """Calculate Volume Profile."""
    if not volumes or not closes:
        return {}

    min_price = min(closes)
    max_price = max(closes)
    price_range = max_price - min_price

    if price_range == 0:
        return {round(min_price, 8): sum(volumes)}

    level_size = price_range / num_levels
    profile = {}

    for i in range(len(closes)):
        level = math.floor((closes[i] - min_price) / level_size)
        level = min(level, num_levels - 1)
        price_level = round(min_price + (level + 0.5) * level_size, 8)

        if price_level not in profile:
            profile[price_level] = 0
        profile[price_level] += volumes[i]

    return profile


def calculate_support_resistance(closes: List[float], num_levels: int = 5) -> List[Dict]:
    """Identify key support and resistance levels using pivot points."""
    if len(closes) < 20:
        return []

    levels = []
    window = 10

    for i in range(window, len(closes) - window):
        current = closes[i]
        left_window = closes[i - window:i]
        right_window = closes[i + 1:i + window + 1]

        if current >= max(left_window) and current >= max(right_window):
            levels.append({"type": "resistance", "price": round(current, 8), "index": i,
                          "strength": "strong" if sum(1 for l in levels if abs(l["price"] - current) / current < 0.01) >= 2 else "normal"})

        if current <= min(left_window) and current <= min(right_window):
            levels.append({"type": "support", "price": round(current, 8), "index": i,
                          "strength": "strong" if sum(1 for l in levels if abs(l["price"] - current) / current < 0.01) >= 2 else "normal"})

    merged = []
    for level in sorted(levels, key=lambda x: x["index"]):
        if merged and abs(merged[-1]["price"] - level["price"]) / level["price"] < 0.005:
            merged[-1]["strength"] = "strong" if merged[-1]["strength"] == "strong" or level["strength"] == "strong" else "normal"
        else:
            merged.append(level)

    return merged[-num_levels * 2:]


def calculate_fibonacci_retracement(high: float, low: float) -> Dict[str, float]:
    """Calculate Fibonacci retracement levels."""
    diff = high - low
    levels = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1.0]
    fib = {}
    for level in levels:
        if diff != 0:
            price = high - (diff * level)
            fib[f"{level * 100:.1f}%"] = round(price, 8)
    return fib


class IndicatorCalculator:
    """Class that computes all technical indicators for given data."""

    def __init__(self, klines: List[Dict]):
        self.klines = klines
        self.opens = [k["open"] for k in klines]
        self.highs = [k["high"] for k in klines]
        self.lows = [k["low"] for k in klines]
        self.closes = [k["close"] for k in klines]
        self.volumes = [k["volume"] for k in klines]
        self.times = [k["time"] for k in klines]

    def get_all_indicators(self) -> Dict:
        """Calculate and return all common indicators."""
        indicators = {}
        indicators["sma_20"] = calculate_sma(self.closes, 20)
        indicators["sma_50"] = calculate_sma(self.closes, 50)
        indicators["ema_9"] = calculate_ema(self.closes, 9)
        indicators["ema_21"] = calculate_ema(self.closes, 21)
        indicators["ema_50"] = calculate_ema(self.closes, 50)
        indicators["rsi"] = calculate_rsi(self.closes, 14)
        indicators["macd"] = calculate_macd(self.closes, 12, 26, 9)
        indicators["bb"] = calculate_bollinger_bands(self.closes, 20, 2.0)
        indicators["atr"] = calculate_atr(self.highs, self.lows, self.closes, 14)
        indicators["stoch"] = calculate_stochastic(self.highs, self.lows, self.closes)
        indicators["volume_profile"] = calculate_volume_profile(self.volumes, self.closes)
        indicators["support_resistance"] = calculate_support_resistance(self.closes)
        if self.closes:
            indicators["fibonacci"] = calculate_fibonacci_retracement(max(self.closes[-50:]), min(self.closes[-50:]))
        return indicators

    def get_last_values(self, indicators: Dict) -> Dict:
        """Get the latest value of each indicator."""
        last_vals = {}

        for name, data in indicators.items():
            if isinstance(data, dict):
                last_vals[name] = {}
                for sub_name, sub_data in data.items():
                    if isinstance(sub_data, list) and sub_data:
                        last_vals[name][sub_name] = sub_data[-1]
                    elif isinstance(sub_data, (int, float)):
                        last_vals[name][sub_name] = sub_data
                    elif isinstance(sub_data, dict):
                        last_vals[name][sub_name] = sub_data
                    else:
                        last_vals[name][sub_name] = None
            elif isinstance(data, list):
                if data and isinstance(data[0], dict):
                    last_vals[name] = data
                elif data:
                    last_vals[name] = data[-1]
                else:
                    last_vals[name] = None
            elif isinstance(data, (int, float)):
                last_vals[name] = data

        return last_vals