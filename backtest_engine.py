"""
Advanced backtesting engine for the crypto trading bot.
Provides detailed performance analysis, multi-strategy comparison, and optimization.
"""
import json
import time
import os
from typing import Dict, List, Optional, Tuple
from datetime import datetime
from config import config
from data_fetcher import data_fetcher
from strategies import strategy_manager
from risk_manager import risk_manager


class BacktestEngine:
    """Advanced backtesting engine with detailed analytics."""
    
    def __init__(self):
        self.results_dir = "backtest_results"
        os.makedirs(self.results_dir, exist_ok=True)
    
    def run_backtest(self, strategy_name: str = None, symbols: List[str] = None,
                     timeframe: str = None, initial_capital: float = 10000,
                     min_confidence: float = 0.5, start_date: str = None,
                     end_date: str = None) -> Dict:
        strategy_name = strategy_name or config.get("strategy", "name")
        symbols = symbols or config.get("trading", "symbols")
        timeframe = timeframe or config.get("trading", "timeframe")
        
        original_strategy = strategy_manager.active_strategy_name
        if strategy_name in strategy_manager.strategies:
            strategy_manager.active_strategy_name = strategy_name
        
        try:
            all_trades = []
            equity_curve = [initial_capital]
            current_balance = initial_capital
            max_balance = initial_capital
            max_drawdown = 0
            positions = {}
            
            for symbol in symbols:
                klines = data_fetcher.get_historical_data(symbol, timeframe, 1000)
                if not klines:
                    continue
                
                for i in range(100, len(klines)):
                    historical = klines[:i]
                    current_candle = klines[i]
                    current_price = current_candle["close"]
                    
                    # Update existing positions
                    closed = []
                    for sym, pos in positions.items():
                        if sym == symbol:
                            pnl = self._check_position(pos, current_price)
                            if pnl is not None:
                                current_balance += pnl
                                all_trades.append({
                                    "symbol": sym,
                                    "side": pos["side"],
                                    "entry_price": pos["entry"],
                                    "exit_price": current_price,
                                    "pnl": pnl,
                                    "pnl_percent": (pnl / pos["entry"]) * 100 if pos["entry"] else 0,
                                    "exit_reason": pos.get("exit_reason", ""),
                                    "timestamp": current_candle.get("time", 0),
                                })
                                closed.append(sym)
                    
                    for sym in closed:
                        del positions[sym]
                    
                    # Generate new signal
                    signal = strategy_manager.get_active_strategy().analyze(symbol, historical)
                    if signal and signal.signal in ["BUY", "SELL"] and signal.confidence >= min_confidence:
                        if symbol not in positions and len(positions) < 3:
                            side = "LONG" if signal.signal == "BUY" else "SHORT"
                            position_size = current_balance * 0.1
                            quantity = position_size / current_price if current_price > 0 else 0
                            positions[symbol] = {
                                "side": side,
                                "entry": current_price,
                                "quantity": quantity,
                                "sl": signal.sl_price,
                                "tp": signal.tp_price,
                                "entry_time": current_candle.get("time", 0),
                            }
                    
                    equity_curve.append(current_balance)
                    max_balance = max(max_balance, current_balance)
                    if max_balance > 0:
                        dd = (max_balance - current_balance) / max_balance * 100
                        max_drawdown = max(max_drawdown, dd)
            
            # Close remaining positions
            for symbol in list(positions.keys()):
                pos = positions[symbol]
                last_price = data_fetcher.get_current_price(symbol) or pos["entry"]
                pnl = self._close_position(pos, last_price)
                current_balance += pnl
                all_trades.append({
                    "symbol": symbol,
                    "side": pos["side"],
                    "entry_price": pos["entry"],
                    "exit_price": last_price,
                    "pnl": pnl,
                    "pnl_percent": (pnl / pos["entry"]) * 100 if pos["entry"] else 0,
                    "exit_reason": "backtest_end",
                    "timestamp": int(time.time() * 1000),
                })
            
            # Calculate metrics
            wins = [t for t in all_trades if t["pnl"] > 0]
            losses = [t for t in all_trades if t["pnl"] <= 0]
            total_pnl = sum(t["pnl"] for t in all_trades)
            roi = (total_pnl / initial_capital) * 100 if initial_capital else 0
            win_rate = (len(wins) / len(all_trades) * 100) if all_trades else 0
            profit_factor = (sum(t["pnl"] for t in wins) / abs(sum(t["pnl"] for t in losses))) if losses else float('inf')
            
            result = {
                "strategy": strategy_name,
                "symbols": symbols,
                "timeframe": timeframe,
                "initial_capital": initial_capital,
                "final_capital": current_balance,
                "total_pnl": total_pnl,
                "roi": roi,
                "total_trades": len(all_trades),
                "winning_trades": len(wins),
                "losing_trades": len(losses),
                "win_rate": win_rate,
                "profit_factor": round(profit_factor, 2) if profit_factor != float('inf') else 999.99,
                "max_drawdown": round(max_drawdown, 2),
                "avg_win": round(sum(t["pnl"] for t in wins) / len(wins), 2) if wins else 0,
                "avg_loss": round(sum(t["pnl"] for t in losses) / len(losses), 2) if losses else 0,
                "max_win": round(max(t["pnl"] for t in all_trades), 2) if all_trades else 0,
                "max_loss": round(min(t["pnl"] for t in all_trades), 2) if all_trades else 0,
                "trades": all_trades,
                "equity_curve": equity_curve,
            }
            
            # Save results
            filename = f"backtest_{strategy_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            filepath = os.path.join(self.results_dir, filename)
            with open(filepath, 'w') as f:
                json.dump(result, f, indent=2, default=str)
            
            return result
            
        finally:
            strategy_manager.active_strategy_name = original_strategy
    
    def _check_position(self, position: Dict, current_price: float) -> Optional[float]:
        if position["side"] == "LONG":
            pnl = (current_price - position["entry"]) * position["quantity"]
            if current_price <= position["sl"]:
                position["exit_reason"] = "stop_loss"
                return pnl
            if current_price >= position["tp"]:
                position["exit_reason"] = "take_profit"
                return pnl
        else:
            pnl = (position["entry"] - current_price) * position["quantity"]
            if current_price >= position["sl"]:
                position["exit_reason"] = "stop_loss"
                return pnl
            if current_price <= position["tp"]:
                position["exit_reason"] = "take_profit"
                return pnl
        return None
    
    def _close_position(self, position: Dict, exit_price: float) -> float:
        if position["side"] == "LONG":
            return (exit_price - position["entry"]) * position["quantity"]
        else:
            return (position["entry"] - exit_price) * position["quantity"]
    
    def compare_strategies(self, symbols: List[str] = None, timeframe: str = None) -> Dict:
        strategies = list(strategy_manager.strategies.keys())
        results = {}
        
        for strategy in strategies:
            try:
                result = self.run_backtest(
                    strategy_name=strategy,
                    symbols=symbols,
                    timeframe=timeframe,
                )
                results[strategy] = {
                    "roi": result["roi"],
                    "win_rate": result["win_rate"],
                    "profit_factor": result["profit_factor"],
                    "total_trades": result["total_trades"],
                    "max_drawdown": result["max_drawdown"],
                }
            except Exception as e:
                print(f"[Backtest] Error testing {strategy}: {e}")
                results[strategy] = {"error": str(e)}
        
        return results
    
    def get_optimized_parameters(self, strategy_name: str) -> Dict:
        results_file = os.path.join(self.results_dir, f"optimize_{strategy_name}.json")
        if os.path.exists(results_file):
            try:
                with open(results_file, 'r') as f:
                    return json.load(f)
            except:
                pass
        return {"message": "No optimization data available"}


# Singleton
backtest_engine = BacktestEngine()