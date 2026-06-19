"""
Main bot orchestration module for the crypto trading bot.
Coordinates data fetching, strategy analysis, risk management, and trade execution.
"""
import time
import json
import logging
import os
from typing import List, Dict, Optional
from datetime import datetime
from config import config
from data_fetcher import data_fetcher
from strategies import strategy_manager, StrategyResult
from risk_manager import risk_manager
from intelligence import intelligence
from live_executor import live_executor


class TradingBot:
    """
    Autonomous crypto trading bot that:
    1. Fetches market data at regular intervals
    2. Analyzes with multiple strategies
    3. Manages risk and positions
    4. Executes trades automatically
    """
    
    def __init__(self):
        self.name = "CryptoHackBoot"
        self.version = "1.0.0"
        self.is_running = False
        self.paused = False
        self.last_check_time = 0
        self.check_interval = config.get_with_default("schedule", "check_interval_minutes", 15) * 60
        self.backtest_mode = config.get_with_default("schedule", "backtest_mode", False)
        self.symbols = config.get("trading", "symbols")
        self.timeframe = config.get("trading", "timeframe")
        
        # Setup logging
        self._setup_logging()
        
        # Performance tracking
        self.cycle_count = 0
        self.signals_generated = 0
        self.trades_executed = 0
        
        self.logger.info(f"[{self.name}] Initialized v{self.version}")
        self.logger.info(f"[{self.name}] Monitoring: {', '.join(self.symbols)}")
        self.logger.info(f"[{self.name}] Strategy: {config.get('strategy', 'name')}")
        self.logger.info(f"[{self.name}] Check interval: {self.check_interval}s")
    
    def _setup_logging(self):
        """Configure logging for the bot."""
        log_level = getattr(logging, config.get_with_default("logging", "level", "INFO"), logging.INFO)
        log_file = config.get_with_default("logging", "file", "trading_bot.log")
        
        logging.basicConfig(
            level=log_level,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(log_file),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(self.name)
    
    def start(self):
        """Start the main bot loop."""
        self.is_running = True
        self.logger.info(f"[{self.name}] Bot started at {datetime.now().isoformat()}")
        
        print(f"""
╔═══════════════════════════════════════════════════╗
║             🤖 CRYPTO HACK BOT v{self.version}            ║
║         Autonomous Trading System Active          ║
╠═══════════════════════════════════════════════════╣
║  Strategy: {config.get('strategy', 'name'):<35}║
║  Symbols: {', '.join(self.symbols):<36}║
║  Timeframe: {self.timeframe:<6}                         ║
║  Interval: {self.check_interval//60}m                              ║
╚═══════════════════════════════════════════════════╝
        """)
        
        # Main loop
        while self.is_running:
            try:
                self.cycle_count += 1
                self.logger.info(f"[Cycle {self.cycle_count}] Starting market analysis...")
                
                # Execute one trading cycle
                results = self.run_cycle()
                
                # Log results
                if results:
                    self._log_results(results)
                
                # Wait for next check interval
                self._wait_for_next_check()
                
            except KeyboardInterrupt:
                self.logger.info("[Bot] Received shutdown signal")
                self.stop()
                break
            except Exception as e:
                self.logger.error(f"[Bot] Error in main loop: {e}", exc_info=True)
                time.sleep(60)  # Wait a minute before retrying
    
    def stop(self):
        """Stop the bot gracefully."""
        self.is_running = False
        summary = risk_manager.get_portfolio_summary()
        self.logger.info(f"[{self.name}] Bot stopped")
        self.logger.info(f"[{self.name}] Final Summary: PnL=${summary['total_pnl']:.2f}, "
                        f"Trades: {summary['total_trades']}, Win Rate: {summary['win_rate']}%")
        
        print(f"""
╔═══════════════════════════════════════════════════╗
║             🤖 CRYPTO HACK BOT STOPPED            ║
╠═══════════════════════════════════════════════════╣
║  Total PnL: ${summary['total_pnl']:<8.2f}                      ║
║  Total Trades: {summary['total_trades']:<5}                         ║
║  Win Rate: {summary['win_rate']:<5.1f}%                         ║
║  Open Positions: {summary['open_positions']:<3}                         ║
╚═══════════════════════════════════════════════════╝
        """)
    
    def pause(self):
        """Pause the bot temporarily."""
        self.paused = True
        self.logger.info("[Bot] Paused")
    
    def resume(self):
        """Resume the bot."""
        self.paused = False
        self.logger.info("[Bot] Resumed")
    
    def run_cycle(self) -> List[Dict]:
        """
        Execute one complete trading cycle:
        1. Fetch market data for all symbols
        2. Run strategies to get signals
        3. Manage existing positions
        4. Execute new trades based on signals
        """
        if self.paused:
            return []
        
        cycle_results = []
        
        # Phase 1: Fetch market data
        self.logger.debug("[Bot] Phase 1: Fetching market data")
        market_data = self._fetch_market_data()
        current_prices = {s: d.get("price", 0) for s, d in market_data.items() if d.get("price")}
        
        if not current_prices:
            self.logger.warning("[Bot] No price data available")
            return []
        
        # Phase 2: Update existing positions
        self.logger.debug("[Bot] Phase 2: Updating positions")
        closed_positions = risk_manager.update_positions(current_prices)
        for closed in closed_positions:
            cycle_results.append({
                "type": "position_closed",
                "details": closed
            })
        
        # Phase 3: Generate trading signals
        self.logger.debug("[Bot] Phase 3: Generating signals")
        portfolio = risk_manager.get_portfolio_summary(current_prices)
        open_symbols = set(risk_manager.positions.keys())
        
        for symbol, data in market_data.items():
            if symbol in open_symbols:
                continue  # Skip symbols we're already trading
            
            klines = data.get("klines", [])
            if not klines:
                continue
            
            signal = self._generate_signal(symbol, klines)
            if signal:
                self.signals_generated += 1
                
                # Phase 4: Execute trade if signal is strong enough
                if signal.signal in ["BUY", "SELL"] and signal.confidence >= 0.5:
                    trade_result = self._execute_trade(signal, current_prices.get(symbol))
                    if trade_result:
                        self.trades_executed += 1
                        cycle_results.append({
                            "type": "trade_executed",
                            "details": trade_result
                        })
                    else:
                        cycle_results.append({
                            "type": "trade_skipped",
                            "details": {
                                "symbol": symbol,
                                "signal": signal.signal,
                                "reason": "Risk check failed or execution error"
                            }
                        })
                else:
                    cycle_results.append({
                        "type": "signal",
                        "details": signal.to_dict()
                    })
        
        return cycle_results
    
    def _fetch_market_data(self) -> Dict[str, Dict]:
        """
        Fetch current market data for all tracked symbols.
        Returns dict of symbol -> { price, klines, overview }
        """
        market_data = {}
        
        for symbol in self.symbols:
            try:
                price = data_fetcher.get_current_price(symbol)
                klines = data_fetcher.get_historical_data(symbol, self.timeframe, 100)
                
                market_data[symbol] = {
                    "price": price,
                    "klines": klines,
                    "overview": {
                        "timestamp": datetime.now().isoformat(),
                        "symbol": symbol,
                    }
                }
                
                # Get 24h ticker for additional info
                try:
                    ticker = data_fetcher.exchange.get_24hr_ticker(symbol)
                    market_data[symbol]["overview"].update({
                        "price_change_24h": float(ticker.get("priceChangePercent", 0)),
                        "volume_24h": float(ticker.get("volume", 0)),
                        "high_24h": float(ticker.get("highPrice", 0)),
                        "low_24h": float(ticker.get("lowPrice", 0)),
                    })
                except:
                    pass
                
            except Exception as e:
                self.logger.error(f"[Bot] Error fetching data for {symbol}: {e}")
        
        return market_data
    
    def _generate_signal(self, symbol: str, klines: List[Dict]) -> Optional[StrategyResult]:
        """
        Generate trading signal for a symbol using the active strategy.
        Also runs all strategies for multi-strategy consensus.
        """
        try:
            # Use consensus from all strategies
            all_results = strategy_manager.analyze_with_all(symbol, klines)
            consensus = strategy_manager.get_consensus_signal(all_results)
            
            # Log all strategy signals for debugging
            if consensus.signal != "HOLD":
                self.logger.info(f"[Signal] {symbol}: {consensus.signal} "
                                f"(Conf: {consensus.confidence:.1%}) - {consensus.reason}")
                
                for strategy_name, result in all_results.items():
                    self.logger.debug(f"  [{strategy_name}] {result.signal} "
                                     f"(Conf: {result.confidence:.1%})")
            
            return consensus
        
        except Exception as e:
            self.logger.error(f"[Bot] Error generating signal for {symbol}: {e}")
            return None
    
    def _execute_trade(self, signal: StrategyResult, current_price: float) -> Optional[Dict]:
        """
        Execute a trade based on a signal.
        Opens a new position with proper sizing and risk management.
        """
        if not current_price or current_price <= 0:
            self.logger.warning(f"[Trade] Invalid price for {signal.symbol}: {current_price}")
            return None
        
        # Determine trade direction
        side = "LONG" if signal.signal == "BUY" else "SHORT"
        
        # Calculate position size
        quantity = risk_manager.get_position_sizing(
            signal.symbol, current_price, signal.confidence
        )
        
        if quantity <= 0:
            self.logger.warning(f"[Trade] Invalid quantity for {signal.symbol}: {quantity}")
            return None
        
        # Use TP/SL from signal or calculate defaults
        tp_price = signal.tp_price if signal.tp_price > 0 else (
            current_price * (1 + config.get("trading", "take_profit_percent") / 100)
            if side == "LONG" else
            current_price * (1 - config.get("trading", "take_profit_percent") / 100)
        )
        
        sl_price = signal.sl_price if signal.sl_price > 0 else (
            current_price * (1 - config.get("trading", "stop_loss_percent") / 100)
            if side == "LONG" else
            current_price * (1 + config.get("trading", "stop_loss_percent") / 100)
        )
        
        # Simulated trade execution (or real if API keys are configured)
        trade_info = {
            "symbol": signal.symbol,
            "side": side,
            "entry_price": current_price,
            "quantity": quantity,
            "stop_loss": sl_price,
            "take_profit": tp_price,
            "confidence": signal.confidence,
            "strategy": config.get("strategy", "name"),
            "reason": signal.reason,
            "timestamp": datetime.now().isoformat(),
        }
        
        # Open position in risk manager
        position = risk_manager.open_position(
            signal.symbol, side, current_price, quantity, sl_price, tp_price
        )
        
        if position:
            self.logger.info(f"✅ [Trade EXECUTED] {side} {signal.symbol}: "
                           f"${current_price:.2f} x {quantity:.6f} "
                           f"(SL: ${sl_price:.2f}, TP: ${tp_price:.2f})")
            
            # In simulation mode, we just track the position
            # In live mode, you'd call exchange.create_market_buy/sell here
            if not config.get("exchange", "api_key"):
                self.logger.info(f"[Trade] SIMULATED trade (no API key configured)")
            
            return trade_info
        
        return None
    
    def _log_results(self, results: List[Dict]):
        """Log cycle results."""
        for result in results:
            rtype = result.get("type", "unknown")
            details = result.get("details", {})
            
            if rtype == "trade_executed":
                self.logger.info(f"[Result] Trade: {details.get('side')} {details.get('symbol')}")
            elif rtype == "position_closed":
                pnl = details.get("pnl", 0)
                pnl_str = f"+${pnl:.2f}" if pnl >= 0 else f"-${abs(pnl):.2f}"
                self.logger.info(f"[Result] Closed {details.get('symbol')}: {pnl_str} ({details.get('reason')})")
            elif rtype == "signal":
                if details.get("signal") != "HOLD":
                    self.logger.info(f"[Result] Signal: {details.get('signal')} {details.get('symbol')} "
                                   f"({details.get('confidence', 0):.1%} confidence)")
        
        # Log portfolio summary every cycle
        summary = risk_manager.get_portfolio_summary()
        self.logger.info(f"[Status] PnL: ${summary['total_pnl']:.2f} | "
                        f"Open: {summary['open_positions']} | "
                        f"Trades: {summary['total_trades']} | "
                        f"Win Rate: {summary['win_rate']}%")
    
    def _wait_for_next_check(self):
        """Wait until the next check interval."""
        if not self.is_running:
            return
        
        if self.backtest_mode:
            return  # Don't wait in backtest mode
        
        next_check = self.last_check_time + self.check_interval
        wait_time = max(0, next_check - time.time())
        
        if wait_time > 0:
            self.logger.debug(f"[Bot] Waiting {wait_time:.0f}s until next check...")
            
            # Wait in smaller increments so we can respond to stop signals
            while wait_time > 0 and self.is_running:
                time.sleep(min(5, wait_time))
                wait_time -= 5
        
        self.last_check_time = time.time()
    
    def get_status(self) -> Dict:
        """Get current bot status."""
        prices = {}
        for symbol in self.symbols:
            try:
                prices[symbol] = data_fetcher.get_current_price(symbol)
            except:
                prices[symbol] = None
        
        portfolio = risk_manager.get_portfolio_summary(prices)
        
        return {
            "name": self.name,
            "version": self.version,
            "running": self.is_running,
            "paused": self.paused,
            "uptime_cycles": self.cycle_count,
            "signals_generated": self.signals_generated,
            "trades_executed": self.trades_executed,
            "last_check": datetime.fromtimestamp(self.last_check_time).isoformat() if self.last_check_time else None,
            "market_prices": prices,
            "portfolio": portfolio,
        }


def run_bot():
    """Convenience function to start the bot."""
    bot = TradingBot()
    try:
        bot.start()
    except KeyboardInterrupt:
        bot.stop()
    return bot