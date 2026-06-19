"""
Forex Connector - MetaTrader 5 integration for the Crypto Hack Bot.
Connects to real Forex brokerage accounts via MT5 terminal.
Requirements: MetaTrader 5 desktop + MT5 Python package installed.
Install: pip install MetaTrader5
"""
import time
import json
import os
from typing import List, Dict, Optional, Tuple
from datetime import datetime, timedelta
from config import config


class ForexConnector:
    """
    Connects to Forex markets via MetaTrader 5.
    Supports any MT5 broker (IC Markets, FXCM, OANDA, etc.)
    """
    
    def __init__(self):
        self.connected = False
        self.mt5 = None
        self.account_info = None
        self.account = config.get_with_default("mt5", "account", 0)
        self.password = config.get_with_default("mt5", "password", "")
        self.server = config.get_with_default("mt5", "server", "")
        self.terminal_path = config.get_with_default("mt5", "terminal_path", "")
        self.symbols_map = self._get_symbols_map()
    
    def _get_symbols_map(self) -> Dict[str, str]:
        """Map our internal symbols to MT5 symbols."""
        return {
            "EUR/USD": "EURUSD",
            "GBP/USD": "GBPUSD",
            "USD/JPY": "USDJPY",
            "AUD/USD": "AUDUSD",
            "USD/CAD": "USDCAD",
            "USD/CHF": "USDCHF",
            "NZD/USD": "NZDUSD",
            "EUR/GBP": "EURGBP",
            "EUR/JPY": "EURJPY",
            "GBP/JPY": "GBPJPY",
            "XAU/USD": "XAUUSD",  # Gold
            "XAG/USD": "XAGUSD",  # Silver
            "BTC/USD": "BTCUSD",
            "ETH/USD": "ETHUSD",
            "US30": "US30",  # Dow Jones
            "SP500": "SP500m",  # S&P 500
            "NAS100": "NAS100",  # Nasdaq
        }
    
    def connect(self) -> bool:
        """Connect to MetaTrader 5 terminal."""
        try:
            import MetaTrader5 as mt5
            self.mt5 = mt5
            
            # Initialize MT5 connection
            if not mt5.initialize(
                path=self.terminal_path if self.terminal_path else None,
                login=self.account,
                password=self.password,
                server=self.server,
                timeout=60000
            ):
                error = mt5.last_error()
                print(f"[ForexConnector] MT5 initialization failed: {error}")
                return False
            
            # Get account info
            self.account_info = mt5.account_info()
            if self.account_info is None:
                print(f"[ForexConnector] Failed to get account info: {mt5.last_error()}")
                return False
            
            self.connected = True
            print(f"[ForexConnector] ✅ Connected to MT5: {self.account_info.login} "
                  f"({self.account_info.server}) - Balance: ${self.account_info.balance:.2f}")
            return True
            
        except ImportError:
            print("[ForexConnector] ❌ MetaTrader5 package not installed.")
            print("  Install with: pip install MetaTrader5")
            print("  Make sure MetaTrader 5 desktop is installed and running.")
            return False
        except Exception as e:
            print(f"[ForexConnector] ❌ Connection error: {e}")
            return False
    
    def disconnect(self):
        """Disconnect from MT5."""
        if self.mt5 and self.connected:
            try:
                self.mt5.shutdown()
                self.connected = False
                print("[ForexConnector] Disconnected from MT5")
            except:
                pass
    
    def is_connected(self) -> bool:
        """Check if connected to MT5."""
        if not self.mt5 or not self.connected:
            return False
        try:
            return self.mt5.terminal_info() is not None
        except:
            self.connected = False
            return False
    
    def get_balance(self) -> float:
        """Get account balance."""
        if not self.is_connected():
            return 0.0
        try:
            info = self.mt5.account_info()
            return info.balance if info else 0.0
        except:
            return 0.0
    
    def get_equity(self) -> float:
        """Get account equity (balance + open positions PnL)."""
        if not self.is_connected():
            return 0.0
        try:
            info = self.mt5.account_info()
            return info.equity if info else 0.0
        except:
            return 0.0
    
    def get_symbol_price(self, symbol: str) -> Optional[float]:
        """Get current price for a symbol."""
        mt5_symbol = self.symbols_map.get(symbol, symbol)
        if not self.is_connected():
            return None
        try:
            tick = self.mt5.symbol_info_tick(mt5_symbol)
            return (tick.ask + tick.bid) / 2 if tick else None
        except:
            return None
    
    def get_rates(self, symbol: str, timeframe: str = "1h", count: int = 100) -> List[Dict]:
        """Get historical rates/candles from MT5."""
        tf_map = {
            "1m": self.mt5.TIMEFRAME_M1,
            "5m": self.mt5.TIMEFRAME_M5,
            "15m": self.mt5.TIMEFRAME_M15,
            "30m": self.mt5.TIMEFRAME_M30,
            "1h": self.mt5.TIMEFRAME_H1,
            "4h": self.mt5.TIMEFRAME_H4,
            "1d": self.mt5.TIMEFRAME_D1,
            "1w": self.mt5.TIMEFRAME_W1,
        }
        mt5_tf = tf_map.get(timeframe, self.mt5.TIMEFRAME_H1)
        mt5_symbol = self.symbols_map.get(symbol, symbol)
        
        if not self.is_connected():
            return []
        
        try:
            rates = self.mt5.copy_rates_from_pos(mt5_symbol, mt5_tf, 0, count)
            if rates is None:
                return []
            
            klines = []
            for r in rates:
                klines.append({
                    "time": r.time * 1000,
                    "open": r.open,
                    "high": r.high,
                    "low": r.low,
                    "close": r.close,
                    "volume": r.tick_volume,
                })
            return klines
        except Exception as e:
            print(f"[ForexConnector] Error getting rates for {symbol}: {e}")
            return []
    
    def place_market_order(self, symbol: str, action: str, volume: float,
                          sl_pips: float = None, tp_pips: float = None) -> Optional[Dict]:
        """
        Place a market order on MT5.
        
        Args:
            symbol: Trading symbol (e.g., "EUR/USD")
            action: "BUY" or "SELL"
            volume: Lot size (e.g., 0.1 for mini lot)
            sl_pips: Stop loss in pips (optional)
            tp_pips: Take profit in pips (optional)
        
        Returns:
            Order result dict or None on failure
        """
        if not self.is_connected():
            print("[ForexConnector] Not connected to MT5")
            return None
        
        mt5_symbol = self.symbols_map.get(symbol, symbol)
        
        try:
            # Get symbol info
            symbol_info = self.mt5.symbol_info(mt5_symbol)
            if symbol_info is None:
                print(f"[ForexConnector] Symbol {mt5_symbol} not found")
                return None
            
            # Ensure symbol is selected
            if not symbol_info.visible:
                if not self.mt5.symbol_select(mt5_symbol, True):
                    print(f"[ForexConnector] Failed to select {mt5_symbol}")
                    return None
            
            # Get current price
            tick = self.mt5.symbol_info_tick(mt5_symbol)
            if tick is None:
                return None
            
            price = tick.ask if action == "BUY" else tick.bid
            
            # Prepare order request
            order_type = self.mt5.ORDER_TYPE_BUY if action == "BUY" else self.mt5.ORDER_TYPE_SELL
            
            request = {
                "action": self.mt5.TRADE_ACTION_DEAL,
                "symbol": mt5_symbol,
                "volume": volume,
                "type": order_type,
                "price": price,
                "deviation": 20,  # Slippage tolerance in points
                "magic": 234000,  # Expert Advisor ID
                "comment": "CryptoHackBot Auto",
                "type_time": self.mt5.ORDER_TIME_GTC,
                "type_filling": self.mt5.ORDER_FILLING_IOC,
            }
            
            # Calculate SL/TP if provided
            if sl_pips:
                point = symbol_info.point
                pip_value = point * 10  # Most Forex pairs
                if action == "BUY":
                    request["sl"] = price - (sl_pips * pip_value)
                else:
                    request["sl"] = price + (sl_pips * pip_value)
            
            if tp_pips:
                point = symbol_info.point
                pip_value = point * 10
                if action == "BUY":
                    request["tp"] = price + (tp_pips * pip_value)
                else:
                    request["tp"] = price - (tp_pips * pip_value)
            
            # Send order
            result = self.mt5.order_send(request)
            
            if result.retcode != self.mt5.TRADE_RETCODE_DONE:
                print(f"[ForexConnector] Order failed: {result.comment} (code: {result.retcode})")
                return None
            
            print(f"[ForexConnector] ✅ Order executed: {action} {volume} {symbol} @ {price}")
            return {
                "order_id": result.order,
                "symbol": symbol,
                "action": action,
                "volume": volume,
                "price": price,
                "sl": request.get("sl", 0),
                "tp": request.get("tp", 0),
                "time": datetime.now().isoformat(),
            }
            
        except Exception as e:
            print(f"[ForexConnector] Error placing order: {e}")
            return None
    
    def close_position(self, position_id: int) -> bool:
        """Close an open position by its ticket number."""
        if not self.is_connected():
            return False
        
        try:
            position = self.mt5.positions_get(ticket=position_id)
            if not position:
                return False
            
            position = position[0]
            tick = self.mt5.symbol_info_tick(position.symbol)
            if tick is None:
                return False
            
            # Determine opposite order type
            order_type = self.mt5.ORDER_TYPE_SELL if position.type == 0 else self.mt5.ORDER_TYPE_BUY
            price = tick.bid if order_type == self.mt5.ORDER_TYPE_SELL else tick.ask
            
            request = {
                "action": self.mt5.TRADE_ACTION_DEAL,
                "symbol": position.symbol,
                "volume": position.volume,
                "type": order_type,
                "position": position_id,
                "price": price,
                "deviation": 20,
                "magic": 234000,
                "comment": "CryptoHackBot Close",
                "type_time": self.mt5.ORDER_TIME_GTC,
                "type_filling": self.mt5.ORDER_FILLING_IOC,
            }
            
            result = self.mt5.order_send(request)
            if result.retcode == self.mt5.TRADE_RETCODE_DONE:
                print(f"[ForexConnector] ✅ Position {position_id} closed")
                return True
            
            print(f"[ForexConnector] Failed to close {position_id}: {result.comment}")
            return False
            
        except Exception as e:
            print(f"[ForexConnector] Error closing position: {e}")
            return False
    
    def get_open_positions(self) -> List[Dict]:
        """Get all open positions."""
        if not self.is_connected():
            return []
        
        try:
            positions = self.mt5.positions_get()
            if positions is None:
                return []
            
            result = []
            for pos in positions:
                result.append({
                    "id": pos.ticket,
                    "symbol": pos.symbol,
                    "type": "BUY" if pos.type == 0 else "SELL",
                    "volume": pos.volume,
                    "open_price": pos.price_open,
                    "current_price": pos.price_current,
                    "sl": pos.sl,
                    "tp": pos.tp,
                    "profit": pos.profit,
                    "swap": pos.swap,
                    "time": datetime.fromtimestamp(pos.time).isoformat(),
                })
            return result
        except Exception as e:
            print(f"[ForexConnector] Error getting positions: {e}")
            return []
    
    def close_all_positions(self) -> int:
        """Close all open positions. Returns count of closed positions."""
        positions = self.get_open_positions()
        count = 0
        for pos in positions:
            if self.close_position(pos["id"]):
                count += 1
            time.sleep(0.5)  # Rate limit
        return count


# Singleton
forex = ForexConnector()