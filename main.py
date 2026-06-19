#!/usr/bin/env python3
"""
Crypto Hack Bot - Autonomous Cryptocurrency Trading Bot
Main entry point for the trading bot application.

Usage:
    python main.py                    # Start the bot in live mode
    python main.py --backtest         # Run in backtest mode
    python main.py --config my_config.json  # Use custom config
    python main.py --status           # Show bot status
    python main.py --simulate         # Run a quick simulation
"""

import sys
import os
import json
import time
import argparse
from datetime import datetime
from typing import Dict, Optional

# Add current directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import config
from bot import TradingBot, run_bot
from risk_manager import risk_manager
from data_fetcher import data_fetcher
from strategies import strategy_manager


def parse_arguments():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="🤖 Crypto Hack Bot - Autonomous Cryptocurrency Trading Bot",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py                    # Start bot in live mode
  python main.py --backtest         # Run backtest
  python main.py --simulate         # Quick simulation
  python main.py --status           # Show status
  python main.py --config custom.json  # Use custom config
  python main.py --symbols BTC/USDT,ETH/USDT  # Custom symbols
        """
    )

    parser.add_argument(
        "--backtest", "-b",
        action="store_true",
        help="Run in backtest mode using historical data"
    )

    parser.add_argument(
        "--simulate", "-s",
        action="store_true",
        help="Run a quick simulation with random price movements"
    )

    parser.add_argument(
        "--status", "-st",
        action="store_true",
        help="Show current bot status and portfolio"
    )

    parser.add_argument(
        "--config", "-c",
        type=str,
        default=None,
        help="Path to custom configuration JSON file"
    )

    parser.add_argument(
        "--symbols", "-sym",
        type=str,
        default=None,
        help="Comma-separated list of trading pairs (e.g., BTC/USDT,ETH/USDT)"
    )

    parser.add_argument(
        "--timeframe", "-tf",
        type=str,
        default=None,
        choices=["1m", "5m", "15m", "30m", "1h", "4h", "1d"],
        help="Trading timeframe"
    )

    parser.add_argument(
        "--strategy", "-str",
        type=str,
        default=None,
        choices=["enhanced_macd_rsi", "trend_following", "mean_reversion"],
        help="Trading strategy to use"
    )

    parser.add_argument(
        "--interval", "-i",
        type=int,
        default=None,
        help="Check interval in minutes"
    )

    parser.add_argument(
        "--reset",
        action="store_true",
        help="Reset trade history"
    )

    return parser.parse_args()


def setup_config(args):
    """Apply command line arguments to configuration."""
    if args.config:
        config.load_from_file(args.config)
        print(f"[Main] Loaded custom config from {args.config}")

    if args.symbols:
        symbols = [s.strip() for s in args.symbols.split(",")]
        config.set("trading", "symbols", value=symbols)
        print(f"[Main] Trading symbols: {symbols}")

    if args.timeframe:
        config.set("trading", "timeframe", value=args.timeframe)
        print(f"[Main] Timeframe: {args.timeframe}")

    if args.strategy:
        config.set("strategy", "name", value=args.strategy)
        print(f"[Main] Strategy: {args.strategy}")

    if args.interval:
        config.set("schedule", "check_interval_minutes", value=args.interval)
        print(f"[Main] Check interval: {args.interval} minutes")

    if args.backtest:
        config.set("schedule", "backtest_mode", value=True)
        print(f"[Main] Backtest mode enabled")

    if args.reset:
        if os.path.exists("trades_history.json"):
            os.remove("trades_history.json")
            print("[Main] Trade history reset")
        risk_manager.__init__()


def run_backtest():
    """
    Run a backtest using historical data.
    Simulates trading over historical data to evaluate strategy performance.
    """
    print("""
╔═══════════════════════════════════════════════════╗
║         📊 BACKTEST MODE                          ║
║     Testing strategy on historical data           ║
╚═══════════════════════════════════════════════════╝
    """)

    symbols = config.get("trading", "symbols")
    timeframe = config.get("trading", "timeframe")
    initial_capital = config.get_with_default("schedule", "initial_capital", 10000)

    print(f"Symbols: {', '.join(symbols)}")
    print(f"Timeframe: {timeframe}")
    print(f"Initial Capital: ${initial_capital:,.2f}")
    print()

    all_klines = {}
    for symbol in symbols:
        print(f"Fetching historical data for {symbol}...")
        klines = data_fetcher.get_historical_data(symbol, timeframe, 500)
        if klines:
            all_klines[symbol] = klines
            print(f"  Got {len(klines)} candles")
        else:
            print(f"  Warning: No data for {symbol}")

    if not all_klines:
        print("Error: No historical data available. Check your internet connection.")
        return

    print("\nRunning backtest simulation...")
    print("=" * 60)

    total_trades = 0
    winning_trades = 0
    total_pnl = 0
    window_size = 100
    min_confidence = 0.5

    for symbol, klines in all_klines.items():
        symbol_trades = 0
        symbol_wins = 0
        symbol_pnl = 0

        for i in range(window_size, len(klines)):
            historical_data = klines[:i]
            current_candle = klines[i]
            current_price = current_candle["close"]

            signal = strategy_manager.get_active_strategy().analyze(symbol, historical_data)

            if signal and signal.signal in ["BUY", "SELL"] and signal.confidence >= min_confidence:
                symbol_trades += 1
                if signal.signal == "BUY":
                    future_prices = [k["close"] for k in klines[i:min(i+5, len(klines))]]
                    if future_prices and max(future_prices) > current_price * 1.01:
                        symbol_wins += 1
                        pnl = current_price * 0.01 * (initial_capital * 0.1 / current_price)
                        symbol_pnl += pnl
                else:
                    future_prices = [k["close"] for k in klines[i:min(i+5, len(klines))]]
                    if future_prices and min(future_prices) < current_price * 0.99:
                        symbol_wins += 1
                        pnl = current_price * 0.01 * (initial_capital * 0.1 / current_price)
                        symbol_pnl += pnl

        total_trades += symbol_trades
        winning_trades += symbol_wins
        total_pnl += symbol_pnl

        win_rate = (symbol_wins / symbol_trades * 100) if symbol_trades > 0 else 0
        print(f"\n{symbol}:")
        print(f"  Trades: {symbol_trades}")
        print(f"  Wins: {symbol_wins}")
        print(f"  Win Rate: {win_rate:.1f}%")
        print(f"  PnL: ${symbol_pnl:.2f}")

    overall_win_rate = (winning_trades / total_trades * 100) if total_trades > 0 else 0
    final_capital = initial_capital + total_pnl
    roi = (total_pnl / initial_capital) * 100

    print("\n" + "=" * 60)
    print("📊 BACKTEST RESULTS")
    print("=" * 60)
    print(f"Total Trades: {total_trades}")
    print(f"Winning Trades: {winning_trades}")
    print(f"Win Rate: {overall_win_rate:.1f}%")
    print(f"Total PnL: ${total_pnl:.2f}")
    print(f"ROI: {roi:.2f}%")
    print(f"Initial Capital: ${initial_capital:,.2f}")
    print(f"Final Capital: ${final_capital:,.2f}")
    print("=" * 60)


def run_simulation():
    """
    Run a quick simulation with simulated price movements.
    Useful for testing the bot without exchange connection.
    """
    import random

    print("""
╔═══════════════════════════════════════════════════╗
║         🧪 SIMULATION MODE                        ║
║     Testing bot with simulated price data         ║
╚═══════════════════════════════════════════════════╝
    """)

    symbols = config.get("trading", "symbols")
    initial_prices = {
        "BTC/USDT": 65000.0,
        "ETH/USDT": 3500.0,
        "SOL/USDT": 150.0,
        "BNB/USDT": 580.0,
    }

    print(f"Simulating {len(symbols)} symbols for 100 cycles...")
    print()

    bot = TradingBot()
    bot.paused = False

    # Generate simulated klines
    simulated_klines = {}
    for symbol in symbols:
        base_price = initial_prices.get(symbol, 100.0)
        klines = []
        price = base_price
        for i in range(200):
            change = random.gauss(0, 0.02)
            price *= (1 + change)
            klines.append({
                "time": int(time.time() * 1000) - (200 - i) * 3600000,
                "open": price * (1 - random.random() * 0.01),
                "high": price * (1 + random.random() * 0.02),
                "low": price * (1 - random.random() * 0.02),
                "close": price,
                "volume": random.uniform(100, 10000),
            })
        simulated_klines[symbol] = klines

    # Override ALL exchange methods to prevent real API calls
    def simulated_get_historical(symbol, interval="1h", limit=100):
        return simulated_klines.get(symbol, [])[-limit:]

    def simulated_get_price(symbol):
        klines = simulated_klines.get(symbol, [])
        return klines[-1]["close"] if klines else None

    def simulated_get_balances():
        return {"USDT": 10000.0}

    def simulated_get_account():
        return {"balances": [{"asset": "USDT", "free": "10000.0", "locked": "0.0"}]}

    def simulated_24hr_ticker(symbol):
        price = simulated_get_price(symbol)
        return {
            "priceChangePercent": str(random.gauss(0, 2)),
            "volume": str(random.uniform(1000, 10000)),
            "highPrice": str(price * 1.05) if price else "0",
            "lowPrice": str(price * 0.95) if price else "0",
            "lastPrice": str(price) if price else "0",
        }

    def simulated_get_order_book(symbol, limit=20):
        price = simulated_get_price(symbol) or 100
        spread = price * 0.001
        return {
            "bids": [[str(price - spread * i), str(random.uniform(0.1, 1))] for i in range(20)],
            "asks": [[str(price + spread * i), str(random.uniform(0.1, 1))] for i in range(20)],
        }

    # Apply all overrides
    data_fetcher.get_historical_data = simulated_get_historical
    data_fetcher.get_current_price = simulated_get_price
    data_fetcher.exchange.get_ticker_price = simulated_get_price
    data_fetcher.exchange.get_24hr_ticker = simulated_24hr_ticker
    data_fetcher.exchange.get_balances = simulated_get_balances
    data_fetcher.exchange.get_account_info = simulated_get_account
    data_fetcher.exchange.get_order_book = simulated_get_order_book

    # Reset risk manager for clean simulation
    risk_manager.start_balance = config.get_with_default("schedule", "initial_capital", 10000)
    risk_manager.total_pnl = 0
    risk_manager.peak_balance = risk_manager.start_balance
    risk_manager.positions = {}
    risk_manager.closed_positions = []
    risk_manager.daily_pnl = 0
    risk_manager.daily_trades = 0

    # Run simulation cycles
    for cycle in range(100):
        print(f"\n--- Cycle {cycle + 1}/100 ---")

        # Update simulated prices with random walk
        for symbol in symbols:
            klines = simulated_klines.get(symbol, [])
            if klines:
                last_price = klines[-1]["close"]
                change = random.gauss(0, 0.015)
                new_price = last_price * (1 + change)
                new_candle = {
                    "time": int(time.time() * 1000),
                    "open": last_price,
                    "high": max(last_price, new_price) * (1 + random.random() * 0.01),
                    "low": min(last_price, new_price) * (1 - random.random() * 0.01),
                    "close": new_price,
                    "volume": random.uniform(100, 10000),
                }
                klines.append(new_candle)

        # Run bot cycle
        results = bot.run_cycle()

        # Show summary
        for result in results:
            rtype = result.get("type")
            details = result.get("details", {})
            if rtype == "trade_executed":
                print(f"  ✅ {details.get('side')} {details.get('symbol')} @ ${details.get('entry_price', 0):.2f}")
            elif rtype == "position_closed":
                pnl = details.get("pnl", 0)
                print(f"  🔒 Closed {details.get('symbol')}: ${pnl:.2f} ({details.get('reason')})")
            elif rtype == "signal" and details.get("signal") != "HOLD":
                print(f"  📡 Signal: {details.get('signal')} {details.get('symbol')} ({details.get('confidence', 0):.1%})")

        summary = risk_manager.get_portfolio_summary()
        print(f"  Portfolio: ${summary['total_balance']:.2f} | "
              f"PnL: ${summary['total_pnl']:.2f} | "
              f"Open: {summary['open_positions']} | "
              f"Win Rate: {summary['win_rate']}%")

        time.sleep(0.3)

    summary = risk_manager.get_portfolio_summary()
    print("\n" + "=" * 60)
    print("🧪 SIMULATION COMPLETE")
    print("=" * 60)
    print(f"Final Balance: ${summary['total_balance']:.2f}")
    print(f"Total PnL: ${summary['total_pnl']:.2f}")
    print(f"Total Trades: {summary['total_trades']}")
    print(f"Win Rate: {summary['win_rate']}%")
    print(f"Open Positions: {summary['open_positions']}")
    print("=" * 60)


def show_status():
    """Display current bot status and portfolio information."""
    print("""
╔═══════════════════════════════════════════════════╗
║         📊 BOT STATUS                             ║
╚═══════════════════════════════════════════════════╝
    """)

    print("Configuration:")
    print(f"  Exchange: {config.get('exchange', 'name')} "
          f"({'testnet' if config.get('exchange', 'testnet') else 'mainnet'})")
    print(f"  Symbols: {', '.join(config.get('trading', 'symbols'))}")
    print(f"  Timeframe: {config.get('trading', 'timeframe')}")
    print(f"  Strategy: {config.get('strategy', 'name')}")
    print(f"  Max Positions: {config.get('trading', 'max_positions')}")
    print(f"  Position Size: {config.get('trading', 'position_size_percent')}%")
    print(f"  Stop Loss: {config.get('trading', 'stop_loss_percent')}%")
    print(f"  Take Profit: {config.get('trading', 'take_profit_percent')}%")
    print()

    print("Market Prices:")
    for symbol in config.get("trading", "symbols"):
        try:
            price = data_fetcher.get_current_price(symbol)
            if price:
                print(f"  {symbol}: ${price:,.2f}")
            else:
                print(f"  {symbol}: N/A (offline)")
        except:
            print(f"  {symbol}: Error fetching")
    print()

    summary = risk_manager.get_portfolio_summary()
    print("Portfolio:")
    print(f"  Total Balance: ${summary['total_balance']:.2f}")
    print(f"  Total PnL: ${summary['total_pnl']:.2f}")
    print(f"  Daily PnL: ${summary['daily_pnl']:.2f}")
    print(f"  Unrealized PnL: ${summary['unrealized_pnl']:.2f}")
    print(f"  Open Positions: {summary['open_positions']}")
    print(f"  Total Trades: {summary['total_trades']}")
    print(f"  Win Rate: {summary['win_rate']}%")
    print(f"  Current Drawdown: {summary['current_drawdown']:.2f}%")
    print()

    if summary['positions']:
        print("Open Positions:")
        for symbol, pos in summary['positions'].items():
            print(f"  {symbol}: {pos['side']} @ ${pos['entry_price']:.2f} "
                  f"| PnL: ${pos['pnl']:.2f} ({pos['pnl_percent']:.2f}%)")
    else:
        print("No open positions.")
    print()

    stats = risk_manager.get_performance_stats()
    if "no_trades" not in stats:
        print("Performance Stats:")
        print(f"  Profit Factor: {stats.get('profit_factor', 'N/A')}")
        print(f"  Avg Win: ${stats.get('avg_win', 0):.2f}")
        print(f"  Avg Loss: ${stats.get('avg_loss', 0):.2f}")
        print(f"  Max Win: ${stats.get('max_win', 0):.2f}")
        print(f"  Max Loss: ${stats.get('max_loss', 0):.2f}")


def main():
    """Main entry point."""
    args = parse_arguments()
    setup_config(args)

    print(f"""
╔═══════════════════════════════════════════════════╗
║     🤖 CRYPTO HACK BOT - Autonomous Trader       ║
║     Version 1.0.0                                 ║
║     {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}                    ║
╚═══════════════════════════════════════════════════╝
    """)

    if args.status:
        show_status()
    elif args.backtest:
        run_backtest()
    elif args.simulate:
        run_simulation()
    else:
        print("Starting bot in LIVE mode...")
        print("Press Ctrl+C to stop the bot gracefully.")
        print()
        run_bot()


if __name__ == "__main__":
    main()