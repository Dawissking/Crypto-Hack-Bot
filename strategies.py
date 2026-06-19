"""
Trading strategies module for the crypto trading bot.
Implements multiple trading strategies that generate buy/sell signals.
"""
from typing import List, Dict, Optional, Tuple
from datetime import datetime
from indicators import (
    IndicatorCalculator, calculate_sma, calculate_ema, calculate_rsi,
    calculate_macd, calculate_bollinger_bands, calculate_atr,
    calculate_stochastic, calculate_support_resistance
)
from config import config


class StrategyResult:
    """Represents the result of a strategy analysis."""
    
    def __init__(self, symbol: str, signal: str, confidence: float = 0.0,
                 reason: str = "", indicators: Dict = None, 
                 entry_price: float = 0.0, tp_price: float = 0.0, 
                 sl_price: float = 0.0):
        self.symbol = symbol
        self.signal = signal  # "BUY", "SELL", "HOLD"
        self.confidence = min(max(confidence, 0.0), 1.0)  # 0.0 to 1.0
        self.reason = reason
        self.indicators = indicators or {}
        self.entry_price = entry_price
        self.tp_price = tp_price
        self.sl_price = sl_price
        self.timestamp = datetime.now()
    
    def __str__(self) -> str:
        return (f"[{self.symbol}] Signal: {self.signal} "
                f"(Confidence: {self.confidence:.1%}) - {self.reason}")
    
    def to_dict(self) -> Dict:
        return {
            "symbol": self.symbol,
            "signal": self.signal,
            "confidence": self.confidence,
            "reason": self.reason,
            "indicators": self.indicators,
            "entry_price": self.entry_price,
            "tp_price": self.tp_price,
            "sl_price": self.sl_price,
            "timestamp": self.timestamp.isoformat(),
        }


class BaseStrategy:
    """Base class for all trading strategies."""
    
    def __init__(self, name: str):
        self.name = name
        self.min_data_points = 100
    
    def analyze(self, symbol: str, klines: List[Dict]) -> Optional[StrategyResult]:
        """Analyze market data and return a trading signal."""
        raise NotImplementedError
    
    def _check_data_quality(self, klines: List[Dict]) -> bool:
        """Check if we have enough quality data."""
        if len(klines) < self.min_data_points:
            return False
        
        # Check for gaps in data (missing candles)
        for i in range(1, len(klines)):
            time_diff = klines[i]["time"] - klines[i - 1]["time"]
            if time_diff > 7200000:  # 2 hours gap
                return False
        
        return True


class EnhancedMACDRSIStrategy(BaseStrategy):
    """
    Enhanced strategy combining MACD, RSI, and Bollinger Bands.
    - MACD for trend direction and momentum
    - RSI for overbought/oversold conditions
    - Bollinger Bands for volatility and mean reversion
    """
    
    def __init__(self):
        super().__init__("enhanced_macd_rsi")
        self.macd_config = config.get("strategy", "macd")
        self.rsi_config = config.get("strategy", "rsi")
        self.bb_config = config.get("strategy", "bb")
        self.ema_config = config.get("strategy", "ema")
    
    def analyze(self, symbol: str, klines: List[Dict]) -> Optional[StrategyResult]:
        if not self._check_data_quality(klines):
            return None
        
        calc = IndicatorCalculator(klines)
        indicators = calc.get_all_indicators()
        last = calc.get_last_values(indicators)
        
        current_price = klines[-1]["close"]
        
        # Extract current indicator values
        rsi = last.get("rsi")
        macd_hist = last.get("macd", {}).get("histogram")
        macd_line = last.get("macd", {}).get("macd_line")
        signal_line = last.get("macd", {}).get("signal_line")
        bb_upper = last.get("bb", {}).get("upper")
        bb_lower = last.get("bb", {}).get("lower")
        bb_middle = last.get("bb", {}).get("middle")
        ema_9 = last.get("ema_9")
        ema_21 = last.get("ema_21")
        ema_50 = last.get("ema_50")
        
        # We need the previous histogram for MACD crossover detection
        macd_hist_list = indicators.get("macd", {}).get("histogram", [])
        prev_macd_hist = macd_hist_list[-2] if len(macd_hist_list) >= 2 else None
        
        if any(v is None for v in [rsi, macd_hist, bb_upper, bb_lower, ema_9, ema_21]):
            return StrategyResult(symbol, "HOLD", 0, "Insufficient indicators")
        
        score = 0
        reasons = []
        
        # --- MACD Analysis ---
        if macd_hist is not None and prev_macd_hist is not None:
            # MACD histogram turning positive (bullish)
            if prev_macd_hist < 0 and macd_hist > 0:
                score += 25
                reasons.append("MACD histogram turned positive")
            # MACD histogram turning negative (bearish)
            elif prev_macd_hist > 0 and macd_hist < 0:
                score -= 25
                reasons.append("MACD histogram turned negative")
            
            # MACD line crossing above signal (bullish)
            if macd_line is not None and signal_line is not None:
                if macd_line > signal_line:
                    score += 15
                    reasons.append("MACD above signal line")
                else:
                    score -= 15
                    reasons.append("MACD below signal line")
        
        # --- RSI Analysis ---
        if rsi is not None:
            if rsi < self.rsi_config["oversold"]:
                score += 20
                reasons.append(f"RSI oversold ({rsi})")
            elif rsi > self.rsi_config["overbought"]:
                score -= 20
                reasons.append(f"RSI overbought ({rsi})")
            elif 40 <= rsi <= 60:
                # Neutral RSI, add small directional bias from trend
                if ema_9 and ema_21 and ema_9 > ema_21:
                    score += 5
                elif ema_9 and ema_21:
                    score -= 5
        
        # --- Bollinger Bands Analysis ---
        if bb_lower is not None and bb_upper is not None:
            # Price near lower band (potential bounce)
            if current_price <= bb_lower * 1.02:
                score += 20
                reasons.append("Price near lower Bollinger Band")
            # Price near upper band (potential reversal)
            elif current_price >= bb_upper * 0.98:
                score -= 20
                reasons.append("Price near upper Bollinger Band")
            
            # Bollinger Band squeeze (low volatility setup for breakout)
            bb_width = (bb_upper - bb_lower) / bb_middle if bb_middle else 0
            if bb_width < 0.05:  # Tight bands suggest breakout soon
                if score > 0:
                    score += 10
                    reasons.append("Bullish Bollinger squeeze")
                elif score < 0:
                    score -= 10
                    reasons.append("Bearish Bollinger squeeze")
        
        # --- Moving Average Analysis ---
        if ema_9 and ema_21:
            # Bullish alignment (short above long)
            if ema_9 > ema_21:
                score += 10
                reasons.append("EMA 9 above EMA 21 (bullish)")
            else:
                score -= 10
                reasons.append("EMA 9 below EMA 21 (bearish)")
            
            # Golden cross / Death cross confirmation
            if ema_50 and ema_21:
                prev_ema_21 = indicators.get("ema_21", [])
                prev_ema_50 = indicators.get("ema_50", [])
                if len(prev_ema_21) >= 2 and len(prev_ema_50) >= 2:
                    prev_21 = prev_ema_21[-2]
                    prev_50 = prev_ema_50[-2]
                    if prev_21 < prev_50 and ema_21 > ema_50:
                        score += 20
                        reasons.append("Golden cross (EMA 21 crossed EMA 50)")
                    elif prev_21 > prev_50 and ema_21 < ema_50:
                        score -= 20
                        reasons.append("Death cross (EMA 21 crossed below EMA 50)")
        
        # --- Volume Confirmation ---
        if len(klines) >= 22:
            recent_volumes = [k["volume"] for k in klines[-22:-1]]
            avg_volume = sum(recent_volumes) / len(recent_volumes) if recent_volumes else 0
            current_volume = klines[-1]["volume"]
            
            if current_volume > avg_volume * 1.5:
                if score > 0:
                    score += 10
                    reasons.append("High volume confirms bullish move")
                elif score < 0:
                    score -= 10
                    reasons.append("High volume confirms bearish move")
        
        # Determine signal based on score
        if score >= 40:
            signal = "BUY"
            confidence = min(abs(score) / 100, 0.95)
            tp_price = current_price * (1 + (config.get("trading", "take_profit_percent") / 100))
            sl_price = current_price * (1 - (config.get("trading", "stop_loss_percent") / 100))
        elif score <= -40:
            signal = "SELL"
            confidence = min(abs(score) / 100, 0.95)
            tp_price = current_price * (1 - (config.get("trading", "take_profit_percent") / 100))
            sl_price = current_price * (1 + (config.get("trading", "stop_loss_percent") / 100))
        else:
            signal = "HOLD"
            confidence = 0
            tp_price = 0
            sl_price = 0
            reasons = ["No strong signal detected"]
        
        return StrategyResult(
            symbol=symbol,
            signal=signal,
            confidence=confidence,
            reason=" | ".join(reasons),
            indicators=last,
            entry_price=current_price,
            tp_price=tp_price,
            sl_price=sl_price,
        )


class TrendFollowingStrategy(BaseStrategy):
    """
    Trend following strategy using multiple timeframe analysis.
    - Uses EMAs to determine trend direction
    - Enters on pullbacks in the direction of the trend
    - Exits when trend reverses
    """
    
    def __init__(self):
        super().__init__("trend_following")
    
    def analyze(self, symbol: str, klines: List[Dict]) -> Optional[StrategyResult]:
        if len(klines) < 100:
            return None
        
        calc = IndicatorCalculator(klines)
        closes = calc.closes
        
        # Calculate EMAs for multiple timeframes
        ema_20 = calculate_ema(closes, 20)
        ema_50 = calculate_ema(closes, 50)
        ema_100 = calculate_ema(closes, 100)
        
        if not ema_20 or not ema_50:
            return StrategyResult(symbol, "HOLD", 0, "Insufficient data")
        
        current_price = closes[-1]
        
        # Determine trend direction
        trend_bullish = ema_20[-1] > ema_50[-1] > (ema_100[-1] if ema_100 else 0)
        trend_bearish = ema_20[-1] < ema_50[-1] < (ema_100[-1] if ema_100 else 0)
        
        # Calculate RSI for pullback detection
        rsi = calculate_rsi(closes, 14)
        
        score = 0
        reasons = []
        
        if trend_bullish:
            reasons.append("Uptrend detected")
            # Look for pullback to EMA 20 or EMA 50
            if rsi and len(rsi) >= 2:
                current_rsi = rsi[-1]
                prev_rsi = rsi[-2]
                if 40 <= current_rsi <= 50 and current_rsi > prev_rsi:
                    score += 50
                    reasons.append(f"Pullback to support with RSI rising ({current_rsi})")
                elif current_price <= ema_20[-1] * 1.01:
                    score += 40
                    reasons.append("Price at EMA 20 support")
        elif trend_bearish:
            reasons.append("Downtrend detected")
            # Look for bounces to EMA 20 or EMA 50
            if rsi and len(rsi) >= 2:
                current_rsi = rsi[-1]
                prev_rsi = rsi[-2]
                if 50 <= current_rsi <= 60 and current_rsi < prev_rsi:
                    score -= 50
                    reasons.append(f"Bounce to resistance with RSI falling ({current_rsi})")
                elif current_price >= ema_20[-1] * 0.99:
                    score -= 40
                    reasons.append("Price at EMA 20 resistance")
        else:
            reasons.append("Sideways/consolidating market")
            return StrategyResult(symbol, "HOLD", 0, " | ".join(reasons))
        
        if score >= 40:
            confidence = min(score / 100, 0.9)
            tp = current_price * 1.05
            sl = current_price * 0.97
            return StrategyResult(symbol, "BUY", confidence, " | ".join(reasons),
                                entry_price=current_price, tp_price=tp, sl_price=sl)
        elif score <= -40:
            confidence = min(abs(score) / 100, 0.9)
            tp = current_price * 0.95
            sl = current_price * 1.03
            return StrategyResult(symbol, "SELL", confidence, " | ".join(reasons),
                                entry_price=current_price, tp_price=tp, sl_price=sl)
        
        return StrategyResult(symbol, "HOLD", 0, " | ".join(reasons))


class MeanReversionStrategy(BaseStrategy):
    """
    Mean reversion strategy based on Bollinger Bands and RSI.
    - Buys when price is below lower band and RSI is oversold
    - Sells when price is above upper band and RSI is overbought
    """
    
    def __init__(self):
        super().__init__("mean_reversion")
    
    def analyze(self, symbol: str, klines: List[Dict]) -> Optional[StrategyResult]:
        if len(klines) < 50:
            return None
        
        calc = IndicatorCalculator(klines)
        indicators = calc.get_all_indicators()
        last = calc.get_last_values(indicators)
        
        current_price = klines[-1]["close"]
        rsi = last.get("rsi")
        bb_upper = last.get("bb", {}).get("upper")
        bb_lower = last.get("bb", {}).get("lower")
        bb_middle = last.get("bb", {}).get("middle")
        
        score = 0
        reasons = []
        
        # Bollinger Band reversion signals
        if bb_lower and current_price < bb_lower:
            score += 35
            reasons.append("Price below lower Bollinger Band")
        
        if bb_upper and current_price > bb_upper:
            score -= 35
            reasons.append("Price above upper Bollinger Band")
        
        # RSI confirmation
        if rsi is not None:
            if rsi < 25:
                score += 25
                reasons.append(f"Deeply oversold RSI ({rsi})")
            elif rsi < 30:
                score += 15
                reasons.append(f"Oversold RSI ({rsi})")
            elif rsi > 75:
                score -= 25
                reasons.append(f"Deeply overbought RSI ({rsi})")
            elif rsi > 70:
                score -= 15
                reasons.append(f"Overbought RSI ({rsi})")
        
        # Volatility check (ATR)
        atr_list = calculate_atr(calc.highs, calc.lows, calc.closes, 14)
        if atr_list and bb_middle:
            atr_ratio = atr_list[-1] / bb_middle
            if atr_ratio > 0.03:  # High volatility
                score *= 0.8  # Reduce signal confidence
                reasons.append("High volatility market")
        
        if score >= 40:
            confidence = min(score / 100, 0.85)
            tp = bb_middle if bb_middle else current_price * 1.03
            sl = current_price * (1 - (atr_list[-1] / current_price * 2)) if atr_list else current_price * 0.97
            return StrategyResult(symbol, "BUY", confidence, " | ".join(reasons),
                                entry_price=current_price, tp_price=tp, sl_price=sl)
        elif score <= -40:
            confidence = min(abs(score) / 100, 0.85)
            tp = bb_middle if bb_middle else current_price * 0.97
            sl = current_price * (1 + (atr_list[-1] / current_price * 2)) if atr_list else current_price * 1.03
            return StrategyResult(symbol, "SELL", confidence, " | ".join(reasons),
                                entry_price=current_price, tp_price=tp, sl_price=sl)
        
        return StrategyResult(symbol, "HOLD", 0, " | ".join(reasons) if reasons else "No reversion signal")


class StrategyManager:
    """Manages multiple strategies and aggregates their signals."""
    
    def __init__(self):
        self.strategies = {
            "enhanced_macd_rsi": EnhancedMACDRSIStrategy(),
            "trend_following": TrendFollowingStrategy(),
            "mean_reversion": MeanReversionStrategy(),
        }
        self.active_strategy_name = config.get("strategy", "name")
    
    def get_active_strategy(self) -> BaseStrategy:
        """Get the currently active strategy."""
        return self.strategies.get(self.active_strategy_name, 
                                   self.strategies["enhanced_macd_rsi"])
    
    def analyze_with_all(self, symbol: str, klines: List[Dict]) -> Dict[str, StrategyResult]:
        """Run all strategies and return results from each."""
        results = {}
        for name, strategy in self.strategies.items():
            try:
                results[name] = strategy.analyze(symbol, klines)
            except Exception as e:
                print(f"[StrategyManager] Error in {name} for {symbol}: {e}")
                results[name] = StrategyResult(symbol, "HOLD", 0, f"Error: {e}")
        return results
    
    def get_consensus_signal(self, results: Dict[str, StrategyResult]) -> StrategyResult:
        """
        Aggregate signals from all strategies using weighted voting.
        Returns the most confident signal or holds if no consensus.
        """
        symbols = list(results.values())[0].symbol if results else ""
        
        buy_votes = 0
        sell_votes = 0
        total_confidence = 0
        
        for name, result in results.items():
            if result.signal == "BUY":
                buy_votes += result.confidence
            elif result.signal == "SELL":
                sell_votes += result.confidence
            total_confidence = max(total_confidence, result.confidence)
        
        # Weighted decision
        if buy_votes > sell_votes and buy_votes > 0.5:
            signal = "BUY"
            confidence = min(buy_votes / 3 + 0.2, 0.95)
            best_result = max(results.values(), key=lambda r: r.confidence if r.signal == "BUY" else 0)
            return StrategyResult(
                symbol=symbols,
                signal="BUY",
                confidence=confidence,
                reason=f"Consensus BUY (buy votes: {buy_votes:.2f}, sell votes: {sell_votes:.2f})",
                indicators=best_result.indicators,
                entry_price=best_result.entry_price,
                tp_price=best_result.tp_price,
                sl_price=best_result.sl_price,
            )
        elif sell_votes > buy_votes and sell_votes > 0.5:
            signal = "SELL"
            confidence = min(sell_votes / 3 + 0.2, 0.95)
            best_result = max(results.values(), key=lambda r: r.confidence if r.signal == "SELL" else 0)
            return StrategyResult(
                symbol=symbols,
                signal="SELL",
                confidence=confidence,
                reason=f"Consensus SELL (buy votes: {buy_votes:.2f}, sell votes: {sell_votes:.2f})",
                indicators=best_result.indicators,
                entry_price=best_result.entry_price,
                tp_price=best_result.tp_price,
                sl_price=best_result.sl_price,
            )
        
        return StrategyResult(symbols, "HOLD", 0, 
                            f"No consensus (buy votes: {buy_votes:.2f}, sell votes: {sell_votes:.2f})")


# Singleton
strategy_manager = StrategyManager()