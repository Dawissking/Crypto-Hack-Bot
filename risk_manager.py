"""
Risk management module for the crypto trading bot.
Manages position sizing, stop losses, drawdown limits, and overall risk exposure.
"""
import os
import json
import time
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
from config import config
from data_fetcher import data_fetcher
from intelligence import intelligence
from live_executor import live_executor


class Position:
    """Represents an active trading position."""
    
    def __init__(self, symbol: str, side: str, entry_price: float, 
                 quantity: float, stop_loss: float, take_profit: float,
                 timestamp: float = None):
        self.symbol = symbol
        self.side = side  # "LONG" or "SHORT"
        self.entry_price = entry_price
        self.quantity = quantity
        self.stop_loss = stop_loss
        self.take_profit = take_profit
        self.trailing_stop = stop_loss
        self.highest_price = entry_price
        self.lowest_price = entry_price
        self.entry_time = timestamp or time.time()
        self.status = "OPEN"
        self.close_price = 0
        self.close_time = 0
        self.pnl = 0
        self.pnl_percent = 0
    
    def update(self, current_price: float) -> Dict:
        """
        Update position state with current price.
        Returns status update: {"action": "HOLD", "reason": ""}
        or {"action": "CLOSE", "reason": "stop_loss_hit", "price": ...}
        """
        if self.status != "OPEN":
            return {"action": "HOLD", "reason": "Already closed"}
        
        # Update highest/lowest prices for trailing stop
        self.highest_price = max(self.highest_price, current_price)
        self.lowest_price = min(self.lowest_price, current_price)
        
        # Calculate current PnL
        if self.side == "LONG":
            self.pnl = (current_price - self.entry_price) * self.quantity
            self.pnl_percent = ((current_price / self.entry_price) - 1) * 100
            
            # Update trailing stop for long positions
            if current_price > self.highest_price * 0.99:
                new_trailing = current_price * (1 - (config.get("trading", "trailing_stop_percent") / 100))
                self.trailing_stop = max(self.trailing_stop, new_trailing)
            
            # Check stop loss
            if current_price <= self.stop_loss:
                return self._close(current_price, "stop_loss_hit")
            # Check trailing stop
            if current_price <= self.trailing_stop:
                return self._close(current_price, "trailing_stop_hit")
            # Check take profit
            if current_price >= self.take_profit:
                return self._close(current_price, "take_profit_hit")
        
        else:  # SHORT
            self.pnl = (self.entry_price - current_price) * self.quantity
            self.pnl_percent = ((self.entry_price / current_price) - 1) * 100
            
            # Update trailing stop for short positions
            if current_price < self.lowest_price * 1.01:
                new_trailing = current_price * (1 + (config.get("trading", "trailing_stop_percent") / 100))
                self.trailing_stop = min(self.trailing_stop, new_trailing)
            
            # Check stop loss
            if current_price >= self.stop_loss:
                return self._close(current_price, "stop_loss_hit")
            # Check trailing stop
            if current_price >= self.trailing_stop:
                return self._close(current_price, "trailing_stop_hit")
            # Check take profit
            if current_price <= self.take_profit:
                return self._close(current_price, "take_profit_hit")
        
        # Check time-based exit
        max_hold_days = config.get("risk_management", "profit_taking_days")
        if max_hold_days and max_hold_days > 0:
            elapsed_days = (time.time() - self.entry_time) / 86400
            if elapsed_days >= max_hold_days:
                return self._close(current_price, "time_exit")
        
        return {"action": "HOLD", "reason": ""}
    
    def _close(self, price: float, reason: str) -> Dict:
        """Close the position and calculate final PnL."""
        self.status = "CLOSED"
        self.close_price = price
        self.close_time = time.time()
        
        # Final PnL calculation
        if self.side == "LONG":
            self.pnl = (price - self.entry_price) * self.quantity
            self.pnl_percent = ((price / self.entry_price) - 1) * 100
        else:
            self.pnl = (self.entry_price - price) * self.quantity
            self.pnl_percent = ((self.entry_price / price) - 1) * 100
        
        return {
            "action": "CLOSE",
            "reason": reason,
            "symbol": self.symbol,
            "side": self.side,
            "entry_price": self.entry_price,
            "exit_price": price,
            "quantity": self.quantity,
            "pnl": round(self.pnl, 2),
            "pnl_percent": round(self.pnl_percent, 2),
            "hold_time_hours": round((self.close_time - self.entry_time) / 3600, 1),
        }
    
    def to_dict(self) -> Dict:
        return {
            "symbol": self.symbol,
            "side": self.side,
            "entry_price": self.entry_price,
            "current_price": 0,
            "quantity": self.quantity,
            "stop_loss": self.stop_loss,
            "take_profit": self.take_profit,
            "trailing_stop": self.trailing_stop,
            "pnl": round(self.pnl, 2),
            "pnl_percent": round(self.pnl_percent, 2),
            "status": self.status,
            "entry_time": datetime.fromtimestamp(self.entry_time).isoformat(),
            "close_time": datetime.fromtimestamp(self.close_time).isoformat() if self.close_time else None,
            "close_price": self.close_price,
        }


class RiskManager:
    """Manages risk across all trading activity."""
    
    def __init__(self):
        self.positions: Dict[str, Position] = {}  # symbol -> Position
        self.closed_positions: List[Dict] = []
        self.daily_pnl = 0
        self.total_pnl = 0
        self.daily_trades = 0
        self.current_drawdown = 0
        self.peak_balance = 0
        self.start_balance = 0
        self.last_reset_date = datetime.now().date()
        self.trade_file = "trades_history.json"
        self._load_trade_history()
    
    def _load_trade_history(self):
        """Load trade history from file."""
        if os.path.exists(self.trade_file):
            try:
                with open(self.trade_file, 'r') as f:
                    data = json.load(f)
                    self.closed_positions = data.get("closed_positions", [])
                    self.total_pnl = data.get("total_pnl", 0)
                    self.peak_balance = data.get("peak_balance", 0)
                    self.start_balance = data.get("start_balance", config.get("schedule", "initial_capital"))
            except Exception as e:
                print(f"[RiskManager] Could not load trade history: {e}")
    
    def _save_trade_history(self):
        """Save trade history to file."""
        try:
            data = {
                "closed_positions": self.closed_positions[-1000:],  # Keep last 1000
                "total_pnl": self.total_pnl,
                "peak_balance": self.peak_balance,
                "start_balance": self.start_balance,
                "last_updated": datetime.now().isoformat(),
            }
            with open(self.trade_file, 'w') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            print(f"[RiskManager] Could not save trade history: {e}")
    
    def _check_daily_reset(self):
        """Reset daily counters if a new day has started."""
        today = datetime.now().date()
        if today != self.last_reset_date:
            self.daily_pnl = 0
            self.daily_trades = 0
            self.last_reset_date = today
            print(f"[RiskManager] Daily reset for {today}")
    
    def can_open_position(self, symbol: str, side: str) -> Tuple[bool, str]:
        """
        Check if we're allowed to open a new position.
        Returns (allowed, reason).
        """
        self._check_daily_reset()
        
        # Check maximum positions
        max_positions = config.get("trading", "max_positions")
        if len(self.positions) >= max_positions:
            return False, f"Maximum positions reached ({max_positions})"
        
        # Check if we already have a position for this symbol
        if symbol in self.positions:
            return False, f"Already have position for {symbol}"
        
        # Check daily loss limit
        max_daily_loss = config.get("risk_management", "max_daily_loss_percent")
        if max_daily_loss and self.daily_pnl < 0:
            daily_loss_pct = abs(self.daily_pnl) / max(self.start_balance, 1) * 100
            if daily_loss_pct >= max_daily_loss:
                return False, f"Daily loss limit reached ({daily_loss_pct:.1f}%)"
        
        # Check drawdown limit
        max_drawdown = config.get("risk_management", "max_drawdown_percent")
        if max_drawdown and self.current_drawdown >= max_drawdown:
            return False, f"Maximum drawdown reached ({self.current_drawdown:.1f}%)"
        
        # Check market volume
        min_volume = config.get("risk_management", "min_volume_24h_usd")
        if min_volume and min_volume > 0:
            try:
                ticker = data_fetcher.exchange.get_24hr_ticker(symbol)
                volume = float(ticker.get("volume", 0)) * float(ticker.get("lastPrice", 0))
                if volume < min_volume:
                    return False, f"Insufficient 24h volume (${volume:,.0f} < ${min_volume:,.0f})"
            except Exception as e:
                print(f"[RiskManager] Could not check volume: {e}")
        
        return True, "OK"
    
    def open_position(self, symbol: str, side: str, entry_price: float, 
                     quantity: float, stop_loss: float, take_profit: float) -> Optional[Position]:
        """Open a new position after risk checks."""
        allowed, reason = self.can_open_position(symbol, side)
        if not allowed:
            print(f"[RiskManager] Cannot open position: {reason}")
            return None
        
        position = Position(symbol, side, entry_price, quantity, stop_loss, take_profit)
        self.positions[symbol] = position
        self.daily_trades += 1
        
        print(f"[RiskManager] Opened {side} position for {symbol}: "
              f"Entry=${entry_price:.2f}, Qty={quantity:.6f}, "
              f"SL=${stop_loss:.2f}, TP=${take_profit:.2f}")
        
        return position
    
    def update_positions(self, prices: Dict[str, float]) -> List[Dict]:
        """
        Update all open positions with current prices.
        Returns list of closed position details.
        """
        closed = []
        symbols_to_remove = []
        
        for symbol, position in self.positions.items():
            price = prices.get(symbol)
            if not price:
                continue
            
            result = position.update(price)
            
            if result["action"] == "CLOSE":
                closed.append(result)
                symbols_to_remove.append(symbol)
                
                # Update PnL tracking
                pnl = result["pnl"]
                self.daily_pnl += pnl
                self.total_pnl += pnl
                self.closed_positions.append(result)
                
                print(f"[RiskManager] Closed {result['side']} {result['symbol']}: "
                      f"PnL=${pnl:.2f} ({result['pnl_percent']:.2f}%) - {result['reason']}")
                
                # 🧠 Learn from this trade for intelligence
                intelligence.learn_from_trade(result)
                
                # Update drawdown tracking
                current_balance = self.start_balance + self.total_pnl
                self.peak_balance = max(self.peak_balance, current_balance)
                if self.peak_balance > 0:
                    self.current_drawdown = (self.peak_balance - current_balance) / self.peak_balance * 100
        
        # Remove closed positions
        for symbol in symbols_to_remove:
            del self.positions[symbol]
        
        # Save history periodically
        if closed:
            self._save_trade_history()
        
        return closed
    
    def get_position_sizing(self, symbol: str, price: float, confidence: float) -> float:
        """
        Calculate position size based on account balance, risk, and confidence.
        Returns quantity to buy/sell.
        """
        # Get balance (simulated if no exchange connection)
        try:
            balances = data_fetcher.exchange.get_balances()
            usdt_balance = balances.get("USDT", 1000)
        except:
            usdt_balance = 1000  # Default simulated balance
        
        # Base position size as percentage of balance
        base_percent = config.get("trading", "position_size_percent") / 100
        
        # Adjust for confidence
        confidence_multiplier = 0.5 + (confidence * 0.5)  # 0.5 to 1.0
        
        # Adjust for number of current positions
        position_count = len(self.positions)
        max_positions = config.get("trading", "max_positions")
        if max_positions > 0:
            position_multiplier = max(0.2, (max_positions - position_count) / max_positions)
        else:
            position_multiplier = 1.0
        
        # Calculate position value
        position_value = usdt_balance * base_percent * confidence_multiplier * position_multiplier
        
        # Convert to quantity
        if price > 0:
            quantity = position_value / price
        else:
            quantity = 0
        
        # Round to reasonable precision
        if price < 1:
            quantity = round(quantity, 6)
        elif price < 100:
            quantity = round(quantity, 4)
        else:
            quantity = round(quantity, 2)
        
        return max(quantity, 0)
    
    def get_portfolio_summary(self, current_prices: Dict[str, float] = None) -> Dict:
        """Get a summary of the current portfolio state."""
        self._check_daily_reset()
        
        # Calculate unrealized PnL
        unrealized_pnl = 0
        for symbol, position in self.positions.items():
            price = current_prices.get(symbol, position.entry_price) if current_prices else position.entry_price
            if position.side == "LONG":
                unrealized_pnl += (price - position.entry_price) * position.quantity
            else:
                unrealized_pnl += (position.entry_price - price) * position.quantity
        
        total_balance = self.start_balance + self.total_pnl + unrealized_pnl
        
        return {
            "total_pnl": round(self.total_pnl, 2),
            "daily_pnl": round(self.daily_pnl, 2),
            "unrealized_pnl": round(unrealized_pnl, 2),
            "total_balance": round(total_balance, 2),
            "open_positions": len(self.positions),
            "total_trades": len(self.closed_positions),
            "daily_trades": self.daily_trades,
            "current_drawdown": round(self.current_drawdown, 2),
            "win_rate": self._calculate_win_rate(),
            "positions": {s: p.to_dict() for s, p in self.positions.items()},
        }
    
    def _calculate_win_rate(self) -> float:
        """Calculate win rate from closed positions."""
        if not self.closed_positions:
            return 0.0
        
        wins = sum(1 for p in self.closed_positions if p.get("pnl", 0) > 0)
        return round(wins / len(self.closed_positions) * 100, 1)
    
    def get_performance_stats(self) -> Dict:
        """Get detailed performance statistics."""
        if not self.closed_positions:
            return {"no_trades": True}
        
        pnls = [p.get("pnl", 0) for p in self.closed_positions]
        winning_trades = [p for p in self.closed_positions if p.get("pnl", 0) > 0]
        losing_trades = [p for p in self.closed_positions if p.get("pnl", 0) <= 0]
        
        avg_win = sum(p.get("pnl", 0) for p in winning_trades) / max(len(winning_trades), 1)
        avg_loss = sum(p.get("pnl", 0) for p in losing_trades) / max(len(losing_trades), 1)
        
        return {
            "total_trades": len(self.closed_positions),
            "winning_trades": len(winning_trades),
            "losing_trades": len(losing_trades),
            "win_rate": self._calculate_win_rate(),
            "avg_win": round(avg_win, 2),
            "avg_loss": round(avg_loss, 2),
            "profit_factor": round(abs(avg_win / avg_loss), 2) if avg_loss != 0 else float('inf'),
            "total_pnl": round(sum(pnls), 2),
            "max_win": round(max(pnls), 2) if pnls else 0,
            "max_loss": round(min(pnls), 2) if pnls else 0,
        }


# Singleton
risk_manager = RiskManager()