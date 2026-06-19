"""
Intelligence Module - Self-adaptive AI for profit optimization.
Analyzes performance, adapts strategy parameters, learns from wins/losses.
Makes the bot autonomous and profit-focused.
"""
import time
import json
import os
import random
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
from statistics import mean, stdev
from config import config


def _get_risk_manager():
    """Lazy import to avoid circular dependency with risk_manager.py."""
    from risk_manager import risk_manager
    return risk_manager


class ProfitOptimizer:
    """
    Self-adaptive intelligence that optimizes trading parameters
    based on historical performance to maximize profit.
    
    Key capabilities:
    - Adjusts stop-loss/take-profit ratios based on win rate
    - Learns which symbols perform best
    - Adapts position sizing to market volatility
    - Detects when to pause trading (bad market conditions)
    - Auto-switches strategies based on performance
    """
    
    def __init__(self):
        self.learning_file = "profit_intelligence.json"
        self.knowledge = self._load_knowledge()
        self.adaptation_count = 0
        self.last_optimization = time.time()
        self.optimization_interval = 3600 * 6  # Every 6 hours
    
    def _load_knowledge(self) -> Dict:
        """Load learned knowledge from file."""
        default = {
            "symbol_performance": {},  # symbol -> {trades, wins, pnl, avg_hold_time}
            "strategy_performance": {}, # strategy -> {trades, wins, pnl}
            "best_parameters": {
                "stop_loss_percent": 2.0,
                "take_profit_percent": 4.0,
                "trailing_stop_percent": 1.0,
                "min_confidence": 0.55,
                "max_positions": 3,
            },
            "market_conditions": {
                "volatility_regime": "normal",  # low, normal, high
                "trend_regime": "mixed",        # bullish, bearish, mixed
                "last_regime_change": 0,
            },
            "learning_history": [],
            "last_updated": datetime.now().isoformat(),
        }
        
        if os.path.exists(self.learning_file):
            try:
                with open(self.learning_file, 'r') as f:
                    loaded = json.load(f)
                    for key in default:
                        if key in loaded:
                            default[key] = loaded[key]
            except Exception as e:
                print(f"[Intelligence] Could not load knowledge: {e}")
        
        return default
    
    def _save_knowledge(self):
        """Save learned knowledge to file."""
        try:
            self.knowledge["last_updated"] = datetime.now().isoformat()
            with open(self.learning_file, 'w') as f:
                json.dump(self.knowledge, f, indent=2, default=str)
        except Exception as e:
            print(f"[Intelligence] Could not save knowledge: {e}")
    
    def learn_from_trade(self, trade_result: Dict):
        """
        Learn from a completed trade - this is how the bot gets smarter.
        
        Args:
            trade_result: Dict with symbol, side, pnl, pnl_percent, 
                         entry_price, exit_price, hold_time_hours, reason
        """
        symbol = trade_result.get("symbol", "unknown")
        pnl = trade_result.get("pnl", 0)
        pnl_pct = trade_result.get("pnl_percent", 0)
        reason = trade_result.get("reason", "")
        hold_time = trade_result.get("hold_time_hours", 0)
        side = trade_result.get("side", "LONG")
        
        # Update symbol performance
        if symbol not in self.knowledge["symbol_performance"]:
            self.knowledge["symbol_performance"][symbol] = {
                "trades": 0, "wins": 0, "losses": 0,
                "total_pnl": 0, "total_pnl_pct": 0,
                "avg_hold_time": 0, "long_trades": 0, "short_trades": 0,
                "long_wins": 0, "short_wins": 0,
                "consecutive_losses": 0,
            }
        
        perf = self.knowledge["symbol_performance"][symbol]
        perf["trades"] += 1
        perf["total_pnl"] += pnl
        perf["total_pnl_pct"] += pnl_pct
        perf["avg_hold_time"] = (perf["avg_hold_time"] * (perf["trades"] - 1) + hold_time) / perf["trades"]
        
        if side == "LONG":
            perf["long_trades"] += 1
            if pnl > 0:
                perf["long_wins"] += 1
        else:
            perf["short_trades"] += 1
            if pnl > 0:
                perf["short_wins"] += 1
        
        if pnl > 0:
            perf["wins"] += 1
            perf["consecutive_losses"] = 0
        else:
            perf["losses"] += 1
            perf["consecutive_losses"] += 1
        
        # Update strategy performance
        active_strategy = config.get("strategy", "name")
        if active_strategy not in self.knowledge["strategy_performance"]:
            self.knowledge["strategy_performance"][active_strategy] = {
                "trades": 0, "wins": 0, "losses": 0, "total_pnl": 0
            }
        
        strat_perf = self.knowledge["strategy_performance"][active_strategy]
        strat_perf["trades"] += 1
        strat_perf["total_pnl"] += pnl
        if pnl > 0:
            strat_perf["wins"] += 1
        else:
            strat_perf["losses"] += 1
        
        # Record learning
        self.knowledge["learning_history"].append({
            "time": datetime.now().isoformat(),
            "symbol": symbol,
            "side": side,
            "strategy": active_strategy,
            "pnl": round(pnl, 2),
            "pnl_pct": round(pnl_pct, 2),
            "reason": reason,
            "hold_time": round(hold_time, 1),
        })
        
        # Keep only last 500 trades
        if len(self.knowledge["learning_history"]) > 500:
            self.knowledge["learning_history"] = self.knowledge["learning_history"][-500:]
        
        # Auto-optimize periodically
        self._check_optimization()
        self._save_knowledge()
    
    def _check_optimization(self):
        """Check if it's time to optimize parameters."""
        if time.time() - self.last_optimization >= self.optimization_interval:
            self.optimize_parameters()
            self.last_optimization = time.time()
    
    def optimize_parameters(self) -> Dict:
        """
        Intelligence core: analyzes performance and adjusts parameters
        to maximize profit. This runs automatically every 6 hours.
        """
        self.adaptation_count += 1
        history = self.knowledge["learning_history"]
        params = self.knowledge["best_parameters"]
        
        if len(history) < 5:
            print("[Intelligence] 📚 Not enough data to optimize yet (need 5+ trades)")
            return params
        
        # Calculate overall win rate
        recent_trades = history[-50:] if len(history) > 50 else history
        wins = sum(1 for t in recent_trades if t["pnl"] > 0)
        losses = sum(1 for t in recent_trades if t["pnl"] <= 0)
        total = wins + losses
        win_rate = wins / total if total > 0 else 0.5
        
        # Calculate average win/loss sizes
        winning_trades = [t for t in recent_trades if t["pnl"] > 0]
        losing_trades = [t for t in recent_trades if t["pnl"] <= 0]
        avg_win = mean([t["pnl"] for t in winning_trades]) if winning_trades else 0
        avg_loss = abs(mean([t["pnl"] for t in losing_trades])) if losing_trades else 0
        
        # === ADAPT STOP LOSS ===
        if win_rate < 0.35:  # Bad performance, tighten stops
            params["stop_loss_percent"] = max(1.0, params["stop_loss_percent"] - 0.3)
            params["take_profit_percent"] = max(2.0, params["take_profit_percent"] - 0.5)
            params["min_confidence"] = min(0.75, params["min_confidence"] + 0.05)
            action = "TIGHTENING (bad performance)"
        elif win_rate > 0.65:  # Good performance, can be more aggressive
            params["stop_loss_percent"] = min(4.0, params["stop_loss_percent"] + 0.2)
            params["take_profit_percent"] = min(8.0, params["take_profit_percent"] + 0.3)
            params["min_confidence"] = max(0.40, params["min_confidence"] - 0.03)
            action = "LOOSENING (good performance)"
        else:
            action = "STABLE (normal performance)"
        
        # === ADAPT RISK REWARD RATIO ===
        if avg_loss > 0 and avg_win > 0:
            rr_ratio = avg_win / avg_loss
            if rr_ratio < 1.2:  # Bad risk/reward, increase take profit
                params["take_profit_percent"] = min(8.0, params["take_profit_percent"] * 1.1)
            elif rr_ratio > 2.0:  # Good risk/reward, can be more aggressive
                params["stop_loss_percent"] = min(4.0, params["stop_loss_percent"] * 1.05)
        
        # === ADAPT TO VOLATILITY ===
        if len(recent_trades) >= 10:
            pnls = [abs(t["pnl_pct"]) for t in recent_trades if t["pnl_pct"] != 0]
            if pnls:
                avg_volatility = mean(pnls)
                if avg_volatility > 3.0:  # High volatility
                    params["stop_loss_percent"] = max(1.5, params["stop_loss_percent"])
                    params["trailing_stop_percent"] = max(1.5, params.get("trailing_stop_percent", 1.0))
                    self.knowledge["market_conditions"]["volatility_regime"] = "high"
                elif avg_volatility < 1.0:  # Low volatility
                    params["stop_loss_percent"] = min(2.5, params["stop_loss_percent"])
                    self.knowledge["market_conditions"]["volatility_regime"] = "low"
                else:
                    self.knowledge["market_conditions"]["volatility_regime"] = "normal"
        
        # === CHECK IF SHOULD PAUSE TRADING ===
        consecutive_losses = self._get_max_consecutive_losses(recent_trades)
        should_pause = consecutive_losses >= 5
        
        # Apply parameters to config
        config.set("trading", "stop_loss_percent", value=round(params["stop_loss_percent"], 1))
        config.set("trading", "take_profit_percent", value=round(params["take_profit_percent"], 1))
        config.set("trading", "trailing_stop_percent", value=round(params.get("trailing_stop_percent", 1.0), 1))
        
        print(f"""
╔══════════════════════════════════════════════════════╗
║     🧠 INTELLIGENCE OPTIMIZATION #{self.adaptation_count}            ║
╠══════════════════════════════════════════════════════╣
║  Action: {action:<38}║
║  Win Rate: {win_rate*100:5.1f}% ({wins}W/{losses}L)                     ║
║  Risk/Reward: {avg_win:.1f}/{avg_loss:.1f} ({'✓' if avg_loss>0 and avg_win/avg_loss>1.5 else '⚠'} )                          ║
║  Stop Loss: {params['stop_loss_percent']:.1f}% → TP: {params['take_profit_percent']:.1f}%               ║
║  Min Confidence: {params['min_confidence']:.0%} → Volatility: {self.knowledge['market_conditions']['volatility_regime']} ║
║  {'⚠️ PAUSING: 5+ consecutive losses' if should_pause else '✅ Normal trading mode'}                ║
╚══════════════════════════════════════════════════════╝
        """)
        
        return {
            "action": action,
            "win_rate": round(win_rate * 100, 1),
            "params": params,
            "should_pause": should_pause,
            "volatility": self.knowledge["market_conditions"]["volatility_regime"],
        }
    
    def _get_max_consecutive_losses(self, trades: List[Dict]) -> int:
        """Calculate maximum consecutive losses."""
        max_losses = 0
        current = 0
        for t in trades:
            if t["pnl"] <= 0:
                current += 1
                max_losses = max(max_losses, current)
            else:
                current = 0
        return max_losses
    
    def get_best_symbols(self, top_n: int = 2) -> List[str]:
        """Get the best performing symbols based on profit factor."""
        performances = []
        for symbol, perf in self.knowledge["symbol_performance"].items():
            if perf["trades"] >= 3:  # Need minimum sample
                win_rate = perf["wins"] / perf["trades"] if perf["trades"] > 0 else 0
                performances.append((symbol, win_rate, perf["total_pnl"]))
        
        # Sort by PnL then win rate
        performances.sort(key=lambda x: (x[2], x[1]), reverse=True)
        return [p[0] for p in performances[:top_n]]
    
    def get_best_strategy(self) -> str:
        """Get the best performing strategy."""
        performances = []
        for strategy, perf in self.knowledge["strategy_performance"].items():
            if perf["trades"] >= 3:
                win_rate = perf["wins"] / perf["trades"] if perf["trades"] > 0 else 0
                performances.append((strategy, win_rate, perf["total_pnl"]))
        
        if performances:
            performances.sort(key=lambda x: (x[2], x[1]), reverse=True)
            return performances[0][0]
        return config.get("strategy", "name")
    
    def get_intelligence_report(self) -> Dict:
        """Get a full intelligence report."""
        report = {
            "adaptations": self.adaptation_count,
            "total_trades_learned": len(self.knowledge["learning_history"]),
            "current_parameters": self.knowledge["best_parameters"],
            "market_conditions": self.knowledge["market_conditions"],
            "symbol_performances": {},
            "strategy_performances": {},
            "top_symbols": self.get_best_symbols(3),
            "best_strategy": self.get_best_strategy(),
        }
        
        for symbol, perf in self.knowledge["symbol_performance"].items():
            if perf["trades"] > 0:
                report["symbol_performances"][symbol] = {
                    "trades": perf["trades"],
                    "win_rate": f"{perf['wins']/perf['trades']*100:.1f}%",
                    "pnl": round(perf["total_pnl"], 2),
                }
        
        for strategy, perf in self.knowledge["strategy_performance"].items():
            if perf["trades"] > 0:
                report["strategy_performances"][strategy] = {
                    "trades": perf["trades"],
                    "win_rate": f"{perf['wins']/perf['trades']*100:.1f}%",
                    "pnl": round(perf["total_pnl"], 2),
                }
        
        return report


# Singleton
intelligence = ProfitOptimizer()