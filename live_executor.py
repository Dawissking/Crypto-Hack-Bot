"""
Live Trade Executor - Real trade execution on Binance & Forex.
Connects the bot's signals to real market orders.
Handles order placement, position management, and profit locking.
"""
import time
from typing import Dict, List, Optional, Tuple
from datetime import datetime
from config import config


def _get_risk_manager():
    from risk_manager import risk_manager
    return risk_manager


def _get_position_class():
    from risk_manager import Position
    return Position


class LiveExecutor:
    """
    Executes real trades on connected accounts.
    Supports Binance (crypto) and MetaTrader 5 (Forex).
    Automatically selects the best available connection.
    """
    
    def __init__(self):
        self.name = "CryptoHackBot Live"
        self.binance_connected = False
        self.forex_connected = False
        self.binance_available = False
        self.forex_available = False
        self.active_mode = "simulation"  # simulation, binance, forex
        self._check_connections()
    
    def _check_connections(self):
        """Check which trading platforms are available."""
        # Check Binance API keys
        api_key = config.get("exchange", "api_key")
        api_secret = config.get("exchange", "api_secret")
        self.binance_available = bool(api_key and api_secret and api_key != "your_binance_api_key_here")
        
        # Check MT5 credentials
        mt5_account = config.get_with_default("mt5", "account", 0)
        mt5_password = config.get_with_default("mt5", "password", "")
        self.forex_available = bool(mt5_account and mt5_password)
        
        if self.binance_available:
            print("[LiveExecutor] ✅ Binance API keys detected - Live crypto trading available")
        if self.forex_available:
            print("[LiveExecutor] ✅ MT5 credentials detected - Live Forex trading available")
    
    def connect_all(self) -> bool:
        """Connect to all available trading platforms."""
        # Connect Binance
        if self.binance_available:
            try:
                from data_fetcher import data_fetcher
                test = data_fetcher.exchange.get_account_info()
                if "balances" in test or "canTrade" in test:
                    self.binance_connected = True
                    print(f"[LiveExecutor] ✅ Binance connected: "
                          f"{'testnet' if config.get('exchange', 'testnet') else 'mainnet'}")
                else:
                    print(f"[LiveExecutor] ❌ Binance connection failed: {test.get('msg', 'Unknown error')}")
            except Exception as e:
                print(f"[LiveExecutor] ❌ Binance error: {e}")
        
        # Connect Forex
        if self.forex_available:
            try:
                from forex_connector import forex
                if forex.connect():
                    self.forex_connected = True
                    balance = forex.get_balance()
                    print(f"[LiveExecutor] ✅ MT5 connected - Balance: ${balance:.2f}")
            except ImportError:
                print("[LiveExecutor] ⚠️ MT5 package not installed, skipping Forex")
            except Exception as e:
                print(f"[LiveExecutor] ❌ MT5 error: {e}")
        
        # Determine active mode
        if self.binance_connected:
            self.active_mode = "binance"
        elif self.forex_connected:
            self.active_mode = "forex"
        else:
            self.active_mode = "simulation"
            print("[LiveExecutor] ⚠️ No live accounts connected - Running in SIMULATION mode")
            return False
        
        print(f"[LiveExecutor] Active mode: {self.active_mode.upper()}")
        return True
    
    def disconnect_all(self):
        """Disconnect all trading platforms."""
        if self.forex_connected:
            try:
                from forex_connector import forex
                forex.disconnect()
            except:
                pass
        self.binance_connected = False
        self.forex_connected = False
        self.active_mode = "simulation"
    
    def get_account_summary(self) -> Dict:
        """Get summary of all connected accounts."""
        summary = {
            "mode": self.active_mode,
            "binance": {"connected": self.binance_connected, "balance": 0},
            "forex": {"connected": self.forex_connected, "balance": 0},
            "total_balance": 0,
        }
        
        if self.binance_connected:
            try:
                from data_fetcher import data_fetcher
                balances = data_fetcher.exchange.get_balances()
                usdt = balances.get("USDT", 0)
                summary["binance"]["balance"] = usdt
                summary["total_balance"] += usdt
            except:
                pass
        
        if self.forex_connected:
            try:
                from forex_connector import forex
                summary["forex"]["balance"] = forex.get_balance()
                summary["total_balance"] += forex.get_balance()
            except:
                pass
        
        return summary
    
    def execute_buy(self, symbol: str, quantity: float, price: float,
                   stop_loss: float, take_profit: float) -> Optional[Dict]:
        """
        Execute a BUY (LONG) order on the active exchange.
        
        Args:
            symbol: Trading pair (e.g., "BTC/USDT")
            quantity: Amount to buy
            price: Entry price
            stop_loss: Stop loss price
            take_profit: Take profit price
        
        Returns:
            Order result dict or None on failure
        """
        print(f"[LiveExecutor] 🚀 EXECUTING BUY: {quantity} {symbol} @ ${price:.2f}")
        
        if self.active_mode == "binance":
            return self._binance_buy(symbol, quantity, price, stop_loss, take_profit)
        elif self.active_mode == "forex":
            return self._forex_buy(symbol, quantity, price, stop_loss, take_profit)
        else:
            # Simulation mode - just log it
            return {
                "order_id": f"SIM_{int(time.time())}",
                "symbol": symbol,
                "side": "BUY",
                "quantity": quantity,
                "price": price,
                "status": "SIMULATED",
                "message": "No live account connected - simulated order"
            }
    
    def execute_sell(self, symbol: str, quantity: float, price: float,
                    stop_loss: float, take_profit: float) -> Optional[Dict]:
        """
        Execute a SELL (SHORT) order on the active exchange.
        """
        print(f"[LiveExecutor] 🚀 EXECUTING SELL: {quantity} {symbol} @ ${price:.2f}")
        
        if self.active_mode == "binance":
            return self._binance_sell(symbol, quantity, price, stop_loss, take_profit)
        elif self.active_mode == "forex":
            return self._forex_sell(symbol, quantity, price, stop_loss, take_profit)
        else:
            return {
                "order_id": f"SIM_{int(time.time())}",
                "symbol": symbol,
                "side": "SELL",
                "quantity": quantity,
                "price": price,
                "status": "SIMULATED",
                "message": "No live account connected - simulated order"
            }
    
    def _binance_buy(self, symbol: str, quantity: float, price: float,
                    stop_loss: float, take_profit: float) -> Optional[Dict]:
        """Execute a buy on Binance with market order."""
        try:
            from data_fetcher import data_fetcher
            exchange = data_fetcher.exchange
            
            # Step 1: Place market buy
            buy_value = quantity * price
            order = exchange.create_market_buy(symbol, buy_value)
            
            if order.get("status") == "FILLED":
                filled_qty = float(order.get("executedQty", quantity))
                avg_price = float(order.get("cummulativeQuoteQty", buy_value)) / filled_qty if filled_qty else price
                
                print(f"[Binance] ✅ BUY filled: {filled_qty} {symbol} @ ${avg_price:.2f}")
                
                # Step 2: Place stop loss order
                sl_order = None
                if stop_loss > 0:
                    sl_qty = self._round_step(symbol, filled_qty)
                    sl_order = exchange.create_order(
                        symbol, "SELL", "STOP_LOSS_LIMIT",
                        sl_qty, stop_loss
                    )
                
                # Step 3: Place take profit order
                tp_order = None
                if take_profit > 0:
                    tp_qty = self._round_step(symbol, filled_qty)
                    tp_order = exchange.create_order(
                        symbol, "SELL", "LIMIT",
                        tp_qty, take_profit
                    )
                
                return {
                    "order_id": order.get("orderId"),
                    "symbol": symbol,
                    "side": "BUY",
                    "quantity": filled_qty,
                    "price": avg_price,
                    "sl_order": sl_order,
                    "tp_order": tp_order,
                    "status": "FILLED",
                    "time": datetime.now().isoformat(),
                }
            else:
                print(f"[Binance] ⚠️ Order not filled: {order}")
                return None
                
        except Exception as e:
            print(f"[Binance] ❌ Buy error: {e}")
            return None
    
    def _binance_sell(self, symbol: str, quantity: float, price: float,
                     stop_loss: float, take_profit: float) -> Optional[Dict]:
        """Execute a sell on Binance with market order."""
        try:
            from data_fetcher import data_fetcher
            exchange = data_fetcher.exchange
            
            qty = self._round_step(symbol, quantity)
            order = exchange.create_market_sell(symbol, qty)
            
            if order.get("status") == "FILLED":
                print(f"[Binance] ✅ SELL filled: {qty} {symbol} @ ${price:.2f}")
                return {
                    "order_id": order.get("orderId"),
                    "symbol": symbol,
                    "side": "SELL",
                    "quantity": qty,
                    "price": price,
                    "status": "FILLED",
                    "time": datetime.now().isoformat(),
                }
            else:
                print(f"[Binance] ⚠️ Sell order not filled: {order}")
                return None
                
        except Exception as e:
            print(f"[Binance] ❌ Sell error: {e}")
            return None
    
    def _forex_buy(self, symbol: str, volume: float, price: float,
                  stop_loss: float, take_profit: float) -> Optional[Dict]:
        """Execute a buy on MT5 Forex."""
        try:
            from forex_connector import forex
            
            # Convert price-based SL/TP to pips
            sl_pips = None
            tp_pips = None
            if stop_loss > 0:
                sl_pips = abs(price - stop_loss) / 0.0001  # Convert to pips
            if take_profit > 0:
                tp_pips = abs(take_profit - price) / 0.0001
            
            result = forex.place_market_order(symbol, "BUY", volume, sl_pips, tp_pips)
            return result
            
        except Exception as e:
            print(f"[Forex] ❌ Buy error: {e}")
            return None
    
    def _forex_sell(self, symbol: str, volume: float, price: float,
                   stop_loss: float, take_profit: float) -> Optional[Dict]:
        """Execute a sell on MT5 Forex."""
        try:
            from forex_connector import forex
            
            sl_pips = None
            tp_pips = None
            if stop_loss > 0:
                sl_pips = abs(price - stop_loss) / 0.0001
            if take_profit > 0:
                tp_pips = abs(take_profit - price) / 0.0001
            
            result = forex.place_market_order(symbol, "SELL", volume, sl_pips, tp_pips)
            return result
            
        except Exception as e:
            print(f"[Forex] ❌ Sell error: {e}")
            return None
    
    def close_position_manually(self, symbol: str, side: str) -> bool:
        """Close a specific position on the exchange."""
        try:
            from data_fetcher import data_fetcher
            exchange = data_fetcher.exchange
            
            # Get current position quantity
            base_asset = symbol.split("/")[0]
            balances = exchange.get_balances()
            qty = balances.get(base_asset, 0)
            
            if qty > 0:
                qty = self._round_step(symbol, qty)
                order = exchange.create_market_sell(symbol, qty)
                return order.get("status") == "FILLED"
            return True
        except Exception as e:
            print(f"[LiveExecutor] Error closing position: {e}")
            return False
    
    def _round_step(self, symbol: str, quantity: float) -> float:
        """
        Round quantity to exchange's lot size rules.
        Binance requires specific decimal places per symbol.
        """
        # Default rounding rules for common symbols
        rounding = {
            "BTC": 6,
            "ETH": 5,
            "SOL": 3,
            "BNB": 4,
            "USDT": 2,
        }
        
        base = symbol.split("/")[0] if "/" in symbol else symbol
        decimals = rounding.get(base, 4)
        return round(quantity, decimals)


# Singleton
live_executor = LiveExecutor()