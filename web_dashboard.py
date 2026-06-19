#!/usr/bin/env python3
"""
🌐 Crypto Hack Bot - Web Dashboard
Interactive web interface for monitoring and controlling the trading bot.
Access at: http://localhost:5000

Usage:
    python web_dashboard.py                    # Start dashboard only
    python web_dashboard.py --port 8080        # Custom port
    python web_dashboard.py --host 0.0.0.0     # Allow external access
"""
import os
import sys
import json
import time
import threading
import webbrowser
import argparse
from typing import Dict, List, Optional
from datetime import datetime, timedelta
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

# Add project to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Import bot modules
from config import config
from bot import TradingBot, run_bot
from risk_manager import risk_manager
from data_fetcher import data_fetcher
from strategies import strategy_manager
from intelligence import intelligence
from live_executor import live_executor

# Try importing optional forex connector
try:
    from forex_connector import forex
    FOREX_AVAILABLE = True
except ImportError:
    FOREX_AVAILABLE = False


# ─── Dashboard State ───────────────────────────────────────────────
class DashboardState:
    """Central state for the dashboard - shared across requests."""
    
    def __init__(self):
        self.bot = None
        self.bot_thread = None
        self.bot_running = False
        self.bot_mode = "stopped"  # stopped, running, paused
        self.last_cycle_results = []
        self.cycle_history = []  # Store last 100 cycles
        self.price_history = {}  # symbol -> [prices]
        self.max_history = 100
        self._lock = threading.Lock()
        
    def start_bot(self):
        """Start the trading bot in a background thread."""
        with self._lock:
            if self.bot_running:
                return False
            
            self.bot = TradingBot()
            self.bot_running = True
            self.bot_mode = "running"
            
            def run():
                try:
                    self.bot.start()
                except Exception as e:
                    print(f"[Dashboard] Bot error: {e}")
                finally:
                    with self._lock:
                        self.bot_running = False
                        self.bot_mode = "stopped"
            
            self.bot_thread = threading.Thread(target=run, daemon=True)
            self.bot_thread.start()
            return True
    
    def stop_bot(self):
        """Stop the trading bot."""
        if self.bot:
            self.bot.stop()
        self.bot_running = False
        self.bot_mode = "stopped"
    
    def pause_bot(self):
        """Pause the trading bot."""
        if self.bot:
            self.bot.pause()
            self.bot_mode = "paused"
    
    def resume_bot(self):
        """Resume the trading bot."""
        if self.bot:
            self.bot.resume()
            self.bot_mode = "running"
    
    def get_state(self) -> Dict:
        """Get complete dashboard state."""
        prices = {}
        for symbol in config.get("trading", "symbols"):
            try:
                price = data_fetcher.get_current_price(symbol)
                if price:
                    prices[symbol] = price
                    
                    # Track price history for charts
                    if symbol not in self.price_history:
                        self.price_history[symbol] = []
                    self.price_history[symbol].append({
                        "time": datetime.now().isoformat(),
                        "price": price
                    })
                    if len(self.price_history[symbol]) > self.max_history:
                        self.price_history[symbol] = self.price_history[symbol][-self.max_history:]
            except:
                prices[symbol] = None
        
        portfolio = risk_manager.get_portfolio_summary(prices)
        stats = risk_manager.get_performance_stats()
        intelligence_report = intelligence.get_intelligence_report()
        
        # Account summary
        account = {"mode": "simulation", "total_balance": 0}
        try:
            account = live_executor.get_account_summary()
        except:
            pass
        
        return {
            "bot": {
                "mode": self.bot_mode,
                "running": self.bot_running,
                "strategy": config.get("strategy", "name"),
                "symbols": config.get("trading", "symbols"),
                "timeframe": config.get("trading", "timeframe"),
                "check_interval": config.get("schedule", "check_interval_minutes"),
                "max_positions": config.get("trading", "max_positions"),
                "testnet": config.get("exchange", "testnet"),
            },
            "market": {
                "prices": prices,
                "price_history": self.price_history,
            },
            "portfolio": portfolio,
            "performance": stats if "no_trades" not in stats else None,
            "intelligence": intelligence_report,
            "account": account,
            "config": {
                "exchange": {
                    "name": config.get("exchange", "name"),
                    "testnet": config.get("exchange", "testnet"),
                    "has_api_key": bool(config.get("exchange", "api_key")),
                },
                "trading": {
                    "symbols": config.get("trading", "symbols"),
                    "timeframe": config.get("trading", "timeframe"),
                    "max_positions": config.get("trading", "max_positions"),
                    "position_size_percent": config.get("trading", "position_size_percent"),
                    "stop_loss_percent": config.get("trading", "stop_loss_percent"),
                    "take_profit_percent": config.get("trading", "take_profit_percent"),
                    "trailing_stop_percent": config.get("trading", "trailing_stop_percent"),
                },
                "strategy": {
                    "name": config.get("strategy", "name"),
                    "available": list(strategy_manager.strategies.keys()),
                },
                "risk_management": {
                    "max_daily_loss_percent": config.get("risk_management", "max_daily_loss_percent"),
                    "max_drawdown_percent": config.get("risk_management", "max_drawdown_percent"),
                    "min_volume_24h_usd": config.get("risk_management", "min_volume_24h_usd"),
                },
            },
            "timestamp": datetime.now().isoformat(),
        }


# ─── HTTP Server ──────────────────────────────────────────────────
dashboard_state = DashboardState()


class DashboardHandler(BaseHTTPRequestHandler):
    """HTTP request handler for the dashboard."""
    
    def _send_json(self, data: Dict, status: int = 200):
        """Send JSON response."""
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.end_headers()
        self.wfile.write(json.dumps(data, indent=2, default=str).encode())
    
    def _send_html(self, html: str, status: int = 200):
        """Send HTML response."""
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.end_headers()
        self.wfile.write(html.encode())
    
    def _send_redirect(self, location: str):
        """Send redirect response."""
        self.send_response(302)
        self.send_header("Location", location)
        self.end_headers()
    
    def _get_post_data(self) -> Dict:
        """Parse POST request body as JSON."""
        content_length = int(self.headers.get("Content-Length", 0))
        if content_length > 0:
            body = self.rfile.read(content_length)
            return json.loads(body.decode())
        return {}
    
    def do_GET(self):
        """Handle GET requests."""
        parsed = urlparse(self.path)
        path = parsed.path
        params = parse_qs(parsed.query)
        
        # API Routes
        if path == "/api/state":
            self._send_json(dashboard_state.get_state())
        
        elif path == "/api/price_history":
            symbol = params.get("symbol", [None])[0]
            history = dashboard_state.price_history
            if symbol and symbol in history:
                self._send_json({"symbol": symbol, "history": history[symbol]})
            else:
                self._send_json({"history": history})
        
        elif path == "/api/trade_history":
            trades = risk_manager.closed_positions[-50:]  # Last 50 trades
            self._send_json({"trades": trades})
        
        elif path == "/api/config":
            self._send_json({
                "config": config.to_dict(),
                "available_strategies": list(strategy_manager.strategies.keys()),
            })
        
        elif path == "/api/intelligence":
            self._send_json(intelligence.get_intelligence_report())
        
        elif path == "/api/positions":
            portfolio = risk_manager.get_portfolio_summary()
            self._send_json({
                "open": [p.to_dict() for p in risk_manager.positions.values()],
                "closed": risk_manager.closed_positions[-20:],
                "portfolio": portfolio,
            })
        
        elif path == "/api/account":
            try:
                account = live_executor.get_account_summary()
                self._send_json(account)
            except:
                self._send_json({"mode": "simulation", "total_balance": 0})
        
        elif path == "/api/market_sentiment":
            symbol = params.get("symbol", [None])[0]
            if symbol:
                sentiment = data_fetcher.calculate_market_sentiment(symbol)
                self._send_json(sentiment)
            else:
                sentiments = {}
                for s in config.get("trading", "symbols"):
                    try:
                        sentiments[s] = data_fetcher.calculate_market_sentiment(s)
                    except:
                        sentiments[s] = {"sentiment": "unknown", "score": 0}
                self._send_json(sentiments)
        
        # Bot control routes (simple GET commands)
        elif path == "/api/bot/start":
            success = dashboard_state.start_bot()
            self._send_json({"success": success, "status": dashboard_state.bot_mode})
        
        elif path == "/api/bot/stop":
            dashboard_state.stop_bot()
            self._send_json({"success": True, "status": dashboard_state.bot_mode})
        
        elif path == "/api/bot/pause":
            dashboard_state.pause_bot()
            self._send_json({"success": True, "status": dashboard_state.bot_mode})
        
        elif path == "/api/bot/resume":
            dashboard_state.resume_bot()
            self._send_json({"success": True, "status": dashboard_state.bot_mode})
        
        elif path == "/api/bot/status":
            self._send_json({"status": dashboard_state.bot_mode})
        
        # Main dashboard page
        elif path == "/" or path == "/dashboard":
            self._send_html(self._get_dashboard_html())
        
        elif path == "/config":
            self._send_html(self._get_config_html())
        
        elif path == "/analytics":
            self._send_html(self._get_analytics_html())
        
        elif path == "/intelligence":
            self._send_html(self._get_intelligence_html())
        
        elif path == "/trades":
            self._send_html(self._get_trades_html())
        
        elif path == "/backtest":
            self._send_html(self._get_backtest_html())
        
        else:
            self._send_html("<h1>404 - Not Found</h1><p>Use / for dashboard</p>", 404)
    
    def do_POST(self):
        """Handle POST requests."""
        parsed = urlparse(self.path)
        path = parsed.path
        
        try:
            data = self._get_post_data()
        except:
            data = {}
        
        if path == "/api/config/update":
            section = data.get("section")
            key = data.get("key")
            value = data.get("value")
            
            if section and key and value is not None:
                config.set(section, key, value=value)
                self._send_json({"success": True, "message": f"Updated {section}.{key}"})
            else:
                self._send_json({"success": False, "message": "Missing section, key, or value"}, 400)
        
        elif path == "/api/config/strategy":
            strategy = data.get("strategy")
            if strategy and strategy in strategy_manager.strategies:
                config.set("strategy", "name", value=strategy)
                strategy_manager.active_strategy_name = strategy
                self._send_json({"success": True, "message": f"Switched to {strategy}"})
            else:
                self._send_json({"success": False, "message": f"Invalid strategy: {strategy}"}, 400)
        
        elif path == "/api/symbols/add":
            symbol = data.get("symbol", "").upper().strip()
            if symbol and "/" in symbol:
                symbols = config.get("trading", "symbols")
                if symbol not in symbols:
                    symbols.append(symbol)
                    config.set("trading", "symbols", value=symbols)
                    self._send_json({"success": True, "symbols": symbols})
                else:
                    self._send_json({"success": False, "message": "Symbol already tracked"})
            else:
                self._send_json({"success": False, "message": "Invalid symbol format (e.g., BTC/USDT)"}, 400)
        
        elif path == "/api/symbols/remove":
            symbol = data.get("symbol", "").upper().strip()
            symbols = config.get("trading", "symbols")
            if symbol in symbols:
                symbols.remove(symbol)
                config.set("trading", "symbols", value=symbols)
                self._send_json({"success": True, "symbols": symbols})
            else:
                self._send_json({"success": False, "message": "Symbol not found"})
        
        elif path == "/api/reset":
            risk_manager.__init__()
            self._send_json({"success": True, "message": "Trade history reset"})
        
        elif path == "/api/backtest/run":
            try:
                from main import run_backtest
                # Use a thread to run backtest so it doesn't block the server
                result = {"success": True, "message": "Backtest completed", "result": {}}
                # We'll run a lightweight backtest here using strategy_manager
                symbols = data.get("symbols") or config.get("trading", "symbols")
                timeframe = data.get("timeframe") or config.get("trading", "timeframe")
                initial_capital = data.get("initial_capital") or config.get_with_default("schedule", "initial_capital", 10000)
                min_confidence = data.get("min_confidence") or 0.5
                strategy_name = data.get("strategy") or config.get("strategy", "name")
                
                # Temporarily switch strategy if needed
                original_strategy = strategy_manager.active_strategy_name
                if strategy_name in strategy_manager.strategies:
                    strategy_manager.active_strategy_name = strategy_name
                
                all_trades = []
                for symbol in symbols:
                    klines = data_fetcher.get_historical_data(symbol, timeframe, 500)
                    if not klines:
                        continue
                    window_size = 100
                    for i in range(window_size, len(klines)):
                        historical = klines[:i]
                        signal = strategy_manager.get_active_strategy().analyze(symbol, historical)
                        if signal and signal.signal in ["BUY", "SELL"] and signal.confidence >= min_confidence:
                            current_price = klines[i]["close"]
                            future = [k["close"] for k in klines[i:min(i+5, len(klines))]]
                            if future:
                                if signal.signal == "BUY" and max(future) > current_price * 1.01:
                                    pnl = current_price * 0.01 * (initial_capital * 0.1 / current_price)
                                    all_trades.append({"symbol": symbol, "pnl": pnl, "win": True})
                                elif signal.signal == "SELL" and min(future) < current_price * 0.99:
                                    pnl = current_price * 0.01 * (initial_capital * 0.1 / current_price)
                                    all_trades.append({"symbol": symbol, "pnl": pnl, "win": True})
                
                # Restore original strategy
                strategy_manager.active_strategy_name = original_strategy
                
                total_pnl = sum(t["pnl"] for t in all_trades)
                wins = sum(1 for t in all_trades if t["win"])
                win_rate = (wins / len(all_trades) * 100) if all_trades else 0
                roi = (total_pnl / initial_capital) * 100
                
                per_symbol = []
                for symbol in symbols:
                    sym_trades = [t for t in all_trades if t["symbol"] == symbol]
                    sym_pnl = sum(t["pnl"] for t in sym_trades)
                    sym_wins = sum(1 for t in sym_trades if t["win"])
                    per_symbol.append({
                        "symbol": symbol,
                        "trades": len(sym_trades),
                        "wins": sym_wins,
                        "win_rate": (sym_wins / len(sym_trades) * 100) if sym_trades else 0,
                        "pnl": sym_pnl,
                    })
                
                result["result"] = {
                    "overall_win_rate": win_rate,
                    "total_pnl": total_pnl,
                    "roi": roi,
                    "total_trades": len(all_trades),
                    "per_symbol": per_symbol,
                }
                self._send_json(result)
            except Exception as e:
                self._send_json({"success": False, "message": str(e)}, 400)
        
        else:
            self._send_json({"success": False, "message": "Unknown endpoint"}, 404)
    
    def do_OPTIONS(self):
        """Handle CORS preflight."""
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
    
    def log_message(self, format, *args):
        """Suppress default logging."""
        if "/api/state" not in args[0]:
            super().log_message(format, *args)
    
    # ─── HTML Pages ───────────────────────────────────────────────
    
    def _get_base_html(self, title: str, content: str, active_page: str = "") -> str:
        """Generate complete HTML page with navigation."""
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title} - Crypto Hack Bot</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
    <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.0/css/all.min.css" rel="stylesheet">
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        :root {{
            --bg-primary: #0a0e17;
            --bg-secondary: #111827;
            --bg-card: #1a2332;
            --bg-card-hover: #1e293b;
            --text-primary: #e2e8f0;
            --text-secondary: #94a3b8;
            --text-muted: #64748b;
            --accent-green: #22c55e;
            --accent-red: #ef4444;
            --accent-blue: #3b82f6;
            --accent-yellow: #eab308;
            --accent-purple: #a855f7;
            --border: #1e293b;
            --nav-height: 60px;
        }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: var(--bg-primary);
            color: var(--text-primary);
            min-height: 100vh;
        }}
        /* Navbar */
        .navbar {{
            background: var(--bg-secondary);
            border-bottom: 1px solid var(--border);
            padding: 0 24px;
            height: var(--nav-height);
            display: flex;
            align-items: center;
            justify-content: space-between;
            position: sticky;
            top: 0;
            z-index: 100;
        }}
        .navbar-brand {{
            display: flex;
            align-items: center;
            gap: 10px;
            font-size: 18px;
            font-weight: 700;
            color: var(--text-primary);
            text-decoration: none;
        }}
        .navbar-brand .logo-icon {{
            font-size: 24px;
        }}
        .navbar-nav {{
            display: flex;
            align-items: center;
            gap: 4px;
        }}
        .nav-link {{
            padding: 8px 14px;
            border-radius: 8px;
            color: var(--text-secondary);
            text-decoration: none;
            font-size: 14px;
            font-weight: 500;
            transition: all 0.2s;
            display: flex;
            align-items: center;
            gap: 6px;
        }}
        .nav-link:hover {{ background: var(--bg-card); color: var(--text-primary); }}
        .nav-link.active {{ background: var(--bg-card); color: var(--accent-blue); }}
        .nav-link i {{ font-size: 14px; }}
        .bot-status-indicator {{
            display: flex;
            align-items: center;
            gap: 6px;
            padding: 6px 12px;
            border-radius: 20px;
            font-size: 12px;
            font-weight: 600;
        }}
        .bot-status-indicator.stopped {{ background: #451a1a; color: var(--accent-red); }}
        .bot-status-indicator.running {{ background: #14532d; color: var(--accent-green); }}
        .bot-status-indicator.paused {{ background: #451a03; color: var(--accent-yellow); }}
        .status-dot {{
            width: 8px; height: 8px; border-radius: 50%;
            animation: pulse 2s infinite;
        }}
        @keyframes pulse {{
            0%, 100% {{ opacity: 1; }}
            50% {{ opacity: 0.5; }}
        }}
        .running .status-dot {{ background: var(--accent-green); }}
        .stopped .status-dot {{ background: var(--accent-red); animation: none; }}
        .paused .status-dot {{ background: var(--accent-yellow); }}
        
        /* Main content */
        .container {{ max-width: 1400px; margin: 0 auto; padding: 20px 24px; }}
        
        /* Cards */
        .card {{
            background: var(--bg-card);
            border: 1px solid var(--border);
            border-radius: 12px;
            padding: 20px;
            transition: all 0.2s;
        }}
        .card:hover {{ border-color: #334155; }}
        .card-header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 16px;
        }}
        .card-title {{
            font-size: 14px;
            font-weight: 600;
            color: var(--text-secondary);
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}
        .card-value {{
            font-size: 28px;
            font-weight: 700;
        }}
        .card-subtitle {{ font-size: 12px; color: var(--text-muted); margin-top: 4px; }}
        
        /* Grid */
        .grid {{ display: grid; gap: 16px; }}
        .grid-2 {{ grid-template-columns: repeat(2, 1fr); }}
        .grid-3 {{ grid-template-columns: repeat(3, 1fr); }}
        .grid-4 {{ grid-template-columns: repeat(4, 1fr); }}
        @media (max-width: 1024px) {{ .grid-4 {{ grid-template-columns: repeat(2, 1fr); }} }}
        @media (max-width: 768px) {{ .grid-3, .grid-2 {{ grid-template-columns: 1fr; }} .grid-4 {{ grid-template-columns: 1fr 1fr; }} }}
        
        /* Tables */
        .table-container {{ overflow-x: auto; }}
        table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
        th {{
            text-align: left;
            padding: 10px 12px;
            color: var(--text-muted);
            font-weight: 600;
            font-size: 11px;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            border-bottom: 1px solid var(--border);
        }}
        td {{
            padding: 10px 12px;
            border-bottom: 1px solid var(--border);
            color: var(--text-primary);
        }}
        tr:hover td {{ background: var(--bg-card-hover); }}
        
        /* Badges */
        .badge {{
            display: inline-flex;
            padding: 2px 8px;
            border-radius: 6px;
            font-size: 11px;
            font-weight: 600;
        }}
        .badge-buy {{ background: #14532d; color: var(--accent-green); }}
        .badge-sell {{ background: #451a1a; color: var(--accent-red); }}
        .badge-hold {{ background: #1e293b; color: var(--text-muted); }}
        .badge-profit {{ background: #14532d; color: var(--accent-green); }}
        .badge-loss {{ background: #451a1a; color: var(--accent-red); }}
        
        /* Buttons */
        .btn {{
            padding: 8px 16px;
            border: none;
            border-radius: 8px;
            font-size: 13px;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.2s;
            display: inline-flex;
            align-items: center;
            gap: 6px;
        }}
        .btn:hover {{ transform: translateY(-1px); }}
        .btn-success {{ background: var(--accent-green); color: white; }}
        .btn-danger {{ background: var(--accent-red); color: white; }}
        .btn-warning {{ background: var(--accent-yellow); color: black; }}
        .btn-primary {{ background: var(--accent-blue); color: white; }}
        .btn-secondary {{ background: var(--bg-card-hover); color: var(--text-primary); }}
        .btn-sm {{ padding: 5px 10px; font-size: 11px; }}
        
        /* Charts */
        .chart-container {{ position: relative; height: 250px; width: 100%; }}
        
        /* Values */
        .text-green {{ color: var(--accent-green); }}
        .text-red {{ color: var(--accent-red); }}
        .text-blue {{ color: var(--accent-blue); }}
        .text-yellow {{ color: var(--accent-yellow); }}
        .text-muted {{ color: var(--text-muted); }}
        .text-right {{ text-align: right; }}
        .mt-4 {{ margin-top: 16px; }}
        .mb-4 {{ margin-bottom: 16px; }}
        .flex {{ display: flex; align-items: center; gap: 8px; }}
        .flex-between {{ display: flex; justify-content: space-between; align-items: center; }}
        
        /* Progress bar */
        .progress-bar {{
            width: 100%;
            height: 6px;
            background: var(--bg-primary);
            border-radius: 3px;
            overflow: hidden;
            margin-top: 8px;
        }}
        .progress-fill {{
            height: 100%;
            border-radius: 3px;
            transition: width 0.5s;
        }}
        
        /* Alert */
        .alert {{
            padding: 12px 16px;
            border-radius: 8px;
            font-size: 13px;
            margin-bottom: 12px;
        }}
        .alert-info {{ background: #1e3a5f; color: #93c5fd; }}
        .alert-warning {{ background: #451a03; color: #fbbf24; }}
        .alert-success {{ background: #14532d; color: var(--accent-green); }}
        
        /* Form */
        .form-group {{ margin-bottom: 12px; }}
        .form-group label {{ display: block; font-size: 12px; color: var(--text-secondary); margin-bottom: 4px; }}
        .form-input {{
            width: 100%;
            padding: 8px 12px;
            background: var(--bg-primary);
            border: 1px solid var(--border);
            border-radius: 6px;
            color: var(--text-primary);
            font-size: 13px;
        }}
        .form-input:focus {{ outline: none; border-color: var(--accent-blue); }}
        .form-select {{
            width: 100%;
            padding: 8px 12px;
            background: var(--bg-primary);
            border: 1px solid var(--border);
            border-radius: 6px;
            color: var(--text-primary);
            font-size: 13px;
            cursor: pointer;
        }}
        
        /* Toast notification */
        .toast {{
            position: fixed;
            bottom: 20px;
            right: 20px;
            padding: 12px 20px;
            border-radius: 10px;
            font-size: 13px;
            font-weight: 500;
            z-index: 1000;
            display: none;
            animation: slideIn 0.3s;
        }}
        @keyframes slideIn {{
            from {{ transform: translateX(100px); opacity: 0; }}
            to {{ transform: translateX(0); opacity: 1; }}
        }}
        .toast-success {{ background: #14532d; color: var(--accent-green); border: 1px solid var(--accent-green); }}
        .toast-error {{ background: #451a1a; color: var(--accent-red); border: 1px solid var(--accent-red); }}
        .toast-info {{ background: #1e3a5f; color: #93c5fd; border: 1px solid var(--accent-blue); }}
        
        /* Loading */
        .loading {{
            display: flex;
            justify-content: center;
            align-items: center;
            padding: 40px;
        }}
        .loading::after {{
            content: "";
            width: 30px;
            height: 30px;
            border: 3px solid var(--border);
            border-top-color: var(--accent-blue);
            border-radius: 50%;
            animation: spin 0.8s linear infinite;
        }}
        @keyframes spin {{ to {{ transform: rotate(360deg); }} }}
        
        h2 {{ font-size: 20px; margin-bottom: 16px; }}
        h3 {{ font-size: 16px; margin-bottom: 12px; color: var(--text-secondary); }}
        
        .section {{ margin-bottom: 24px; }}
    </style>
</head>
<body>
    <nav class="navbar">
        <a href="/" class="navbar-brand">
            <span class="logo-icon">🤖</span>
            Crypto Hack Bot
            <span id="navStatus" class="bot-status-indicator stopped">
                <span class="status-dot"></span>
                <span id="navStatusText">Offline</span>
            </span>
        </a>
        <div class="navbar-nav">
            <a href="/" class="nav-link {'active' if active_page == 'dashboard' else ''}">
                <i class="fas fa-chart-line"></i> Dashboard
            </a>
            <a href="/trades" class="nav-link {'active' if active_page == 'trades' else ''}">
                <i class="fas fa-exchange-alt"></i> Trades
            </a>
            <a href="/analytics" class="nav-link {'active' if active_page == 'analytics' else ''}">
                <i class="fas fa-chart-bar"></i> Analytics
            </a>
            <a href="/intelligence" class="nav-link {'active' if active_page == 'intelligence' else ''}">
                <i class="fas fa-brain"></i> Intelligence
            </a>
            <a href="/config" class="nav-link {'active' if active_page == 'config' else ''}">
                <i class="fas fa-cog"></i> Config
            </a>
            <a href="/backtest" class="nav-link {'active' if active_page == 'backtest' else ''}">
                <i class="fas fa-flask"></i> Backtest
            </a>
        </div>
    </nav>
    <div class="container">
        {content}
    </div>
    <div id="toast" class="toast"></div>
    <script>
        let autoRefresh = true;
        let baseRefreshInterval = 5000;
        let refreshTimer = null;
        let lastRefreshTime = 0;
        let refreshCount = 0;
        
        function startAutoRefresh() {{
            if (refreshTimer) clearInterval(refreshTimer);
            refreshTimer = setInterval(() => {{
                if (!autoRefresh) return;
                const now = Date.now();
                const state = currentState;
                let interval = baseRefreshInterval;
                
                // Adaptive interval based on bot state
                if (state?.bot?.mode === 'running') {{
                    interval = Math.min(baseRefreshInterval, 3000); // faster when running
                }} else if (state?.bot?.mode === 'stopped') {{
                    interval = Math.max(baseRefreshInterval, 10000); // slower when stopped
                }}
                
                // Throttle if tab not visible
                if (document.hidden) {{
                    interval *= 3;
                }}
                
                if (now - lastRefreshTime >= interval) {{
                    refreshState();
                    lastRefreshTime = now;
                    refreshCount++;
                }}
            }}, 1000);
        }}
        
        function stopAutoRefresh() {{
            if (refreshTimer) {{ clearInterval(refreshTimer); refreshTimer = null; }}
        }}
        
        function toggleAutoRefresh() {{
            autoRefresh = !autoRefresh;
            const btn = document.getElementById('refreshToggle');
            if (btn) {{
                btn.textContent = autoRefresh ? '⏸ Pause Refresh' : '▶ Resume Refresh';
                btn.className = autoRefresh ? 'btn btn-warning btn-sm' : 'btn btn-success btn-sm';
            }}
            if (autoRefresh) startAutoRefresh();
            else stopAutoRefresh();
        }}
        
        // Toast notifications
        function showToast(message, type = 'info') {{
            const toast = document.getElementById('toast');
            toast.className = `toast toast-${{type}}`;
            toast.textContent = message;
            toast.style.display = 'block';
            setTimeout(() => {{ toast.style.display = 'none'; }}, 3000);
        }}
        
        // Format helpers
        function formatPrice(price) {{
            if (!price || price === 0) return '$0.00';
            if (price < 0.01) return '$' + price.toFixed(6);
            if (price < 1) return '$' + price.toFixed(4);
            if (price < 100) return '$' + price.toFixed(2);
            return '$' + price.toLocaleString(undefined, {{ minimumFractionDigits: 2, maximumFractionDigits: 2 }});
        }}
        
        function formatPnl(pnl) {{
            if (pnl === undefined || pnl === null) return '-';
            const formatted = pnl >= 0 ? '+' + pnl.toFixed(2) : pnl.toFixed(2);
            return `<span class="${{pnl >= 0 ? 'text-green' : 'text-red'}}">${{formatted}}</span>`;
        }}
        
        function formatPercent(val) {{
            if (val === undefined || val === null) return '-';
            const formatted = val.toFixed(2) + '%';
            return `<span class="${{val >= 0 ? 'text-green' : 'text-red'}}">${{formatted}}</span>`;
        }}
        
        function formatTime(isoStr) {{
            if (!isoStr) return '-';
            try {{
                const d = new Date(isoStr);
                return d.toLocaleTimeString();
            }} catch {{ return isoStr; }}
        }}
        
        function formatDate(isoStr) {{
            if (!isoStr) return '-';
            try {{
                const d = new Date(isoStr);
                return d.toLocaleString();
            }} catch {{ return isoStr; }}
        }}
        
        // Update navbar status
        function updateNavStatus(state) {{
            const indicator = document.getElementById('navStatus');
            const text = document.getElementById('navStatusText');
            const mode = state?.bot?.mode || 'stopped';
            
            indicator.className = `bot-status-indicator ${{mode}}`;
            if (mode === 'running') {{
                text.textContent = 'Running';
            }} else if (mode === 'paused') {{
                text.textContent = 'Paused';
            }} else {{
                text.textContent = 'Offline';
            }}
        }}
        
        // Fetch state from API
        async function fetchState() {{
            try {{
                const response = await fetch('/api/state');
                return await response.json();
            }} catch (e) {{
                return null;
            }}
        }}
        
        // Fetch JSON from any endpoint
        async function fetchJSON(url) {{
            try {{
                const response = await fetch(url);
                return await response.json();
            }} catch (e) {{
                return null;
            }}
        }}
        
        // Generic state refresh function
        async function refreshState() {{
            const state = await fetchState();
            if (state) {{
                updateNavStatus(state);
                updateDashboard?.();
            }}
        }}
        
        // Start auto-refresh on page load
        document.addEventListener('DOMContentLoaded', () => {{
            startAutoRefresh();
            refreshState();
        }});
    </script>
</body>
</html>"""
    
    def _get_dashboard_html(self) -> str:
        """Generate the main dashboard page."""
        return self._get_base_html("Dashboard", """
<div class="section">
    <div class="flex-between mb-4">
        <h2><i class="fas fa-chart-line text-blue"></i> Live Dashboard</h2>
        <div class="flex">
            <button class="btn btn-success" onclick="controlBot('start')" id="btnStart">
                <i class="fas fa-play"></i> Start Bot
            </button>
            <button class="btn btn-warning" onclick="controlBot('pause')" id="btnPause" style="display:none">
                <i class="fas fa-pause"></i> Pause
            </button>
            <button class="btn btn-danger" onclick="controlBot('stop')" id="btnStop" style="display:none">
                <i class="fas fa-stop"></i> Stop
            </button>
        </div>
    </div>
</div>

<!-- Market Prices -->
<div class="section">
    <h3><i class="fas fa-dollar-sign text-green"></i> Market Prices</h3>
    <div class="grid grid-4" id="priceCards">
        <div class="card"><div class="loading"></div></div>
    </div>
</div>

<!-- Portfolio Overview -->
<div class="section">
    <h3><i class="fas fa-wallet text-blue"></i> Portfolio</h3>
    <div class="grid grid-4" id="portfolioCards">
        <div class="card"><div class="loading"></div></div>
    </div>
</div>

<div class="grid grid-2">
    <!-- Price Chart -->
    <div class="section">
        <h3><i class="fas fa-chart-area text-yellow"></i> Price Chart</h3>
        <div class="card">
            <div class="chart-container">
                <canvas id="priceChart"></canvas>
            </div>
        </div>
    </div>
    
    <!-- Positions -->
    <div class="section">
        <h3><i class="fas fa-briefcase text-purple"></i> Open Positions</h3>
        <div class="card" id="positionsCard">
            <div class="loading"></div>
        </div>
    </div>
</div>

<!-- Recent Trades -->
<div class="section">
    <h3><i class="fas fa-history text-blue"></i> Recent Trades</h3>
    <div class="card" id="tradesCard">
        <div class="loading"></div>
    </div>
</div>

<script>
let priceChartInstance = null;
let currentState = null;

async function updateDashboard() {
    const state = await fetchState();
    if (!state) return;
    currentState = state;
    
    updateBotControls(state.bot);
    updatePriceCards(state.market);
    updatePortfolioCards(state.portfolio);
    updatePositions(state.portfolio);
    updateTrades(state);
    updatePriceChart(state.market);
}

function updateBotControls(bot) {
    const startBtn = document.getElementById('btnStart');
    const pauseBtn = document.getElementById('btnPause');
    const stopBtn = document.getElementById('btnStop');
    
    if (bot.mode === 'running') {
        startBtn.style.display = 'none';
        pauseBtn.style.display = '';
        stopBtn.style.display = '';
        pauseBtn.innerHTML = '<i class="fas fa-pause"></i> Pause';
    } else if (bot.mode === 'paused') {
        startBtn.style.display = 'none';
        pauseBtn.style.display = '';
        stopBtn.style.display = '';
        pauseBtn.innerHTML = '<i class="fas fa-play"></i> Resume';
    } else {
        startBtn.style.display = '';
        pauseBtn.style.display = 'none';
        stopBtn.style.display = 'none';
    }
}

function updatePriceCards(market) {
    const container = document.getElementById('priceCards');
    const prices = market.prices || {};
    const symbols = Object.keys(prices);
    
    if (symbols.length === 0) {
        container.innerHTML = '<div class="card"><div class="text-muted">No price data available</div></div>';
        return;
    }
    
    container.innerHTML = symbols.map(sym => {
        const price = prices[sym];
        const priceStr = price ? formatPrice(price) : '<span class="text-muted">Offline</span>';
        return `
            <div class="card">
                <div class="card-title">${sym}</div>
                <div class="card-value">${priceStr}</div>
            </div>
        `;
    }).join('');
}

function updatePortfolioCards(portfolio) {
    const container = document.getElementById('portfolioCards');
    const items = [
        { label: 'Total Balance', value: formatPrice(portfolio.total_balance), color: 'text-green' },
        { label: 'Total PnL', value: formatPnl(portfolio.total_pnl), color: portfolio.total_pnl >= 0 ? 'text-green' : 'text-red' },
        { label: 'Win Rate', value: portfolio.win_rate + '%', color: 'text-blue' },
        { label: 'Open Positions', value: portfolio.open_positions, color: 'text-yellow' },
    ];
    
    container.innerHTML = items.map(item => `
        <div class="card">
            <div class="card-title">${item.label}</div>
            <div class="card-value ${item.color}">${item.value}</div>
        </div>
    `).join('');
}

function updatePositions(portfolio) {
    const container = document.getElementById('positionsCard');
    const positions = portfolio.positions || {};
    const posList = Object.values(positions);
    
    if (posList.length === 0) {
        container.innerHTML = '<div class="text-muted">No open positions</div>';
        return;
    }
    
    let html = '<div class="table-container"><table>';
    html += '<tr><th>Symbol</th><th>Side</th><th>Entry</th><th>PnL</th><th>Current</th></tr>';
    
    posList.forEach(pos => {
        const pnlClass = pos.pnl >= 0 ? 'text-green' : 'text-red';
        html += `<tr>
            <td><strong>${pos.symbol}</strong></td>
            <td><span class="badge ${pos.side === 'LONG' ? 'badge-buy' : 'badge-sell'}">${pos.side}</span></td>
            <td>${formatPrice(pos.entry_price)}</td>
            <td class="${pnlClass}">${pos.pnl >= 0 ? '+' : ''}${pos.pnl.toFixed(2)}</td>
            <td>${pos.pnl_percent >= 0 ? '+' : ''}${pos.pnl_percent.toFixed(2)}%</td>
        </tr>`;
    });
    
    html += '</table></div>';
    container.innerHTML = html;
}

function updateTrades(state) {
    const container = document.getElementById('tradesCard');
    const trades = state?.performance ? [] : [];  // Will get from trade_history endpoint
    
    fetchJSON('/api/trade_history').then(data => {
        if (!data || !data.trades || data.trades.length === 0) {
            container.innerHTML = '<div class="text-muted">No trades yet</div>';
            return;
        }
        
        const recentTrades = data.trades.slice(-20).reverse();
        let html = '<div class="table-container"><table>';
        html += '<tr><th>Time</th><th>Symbol</th><th>Side</th><th>PnL</th><th>Reason</th></tr>';
        
        recentTrades.forEach(t => {
            const pnl = t.pnl || 0;
            const pnlClass = pnl >= 0 ? 'text-green' : 'text-red';
            const badgeClass = t.side === 'LONG' ? 'badge-buy' : 'badge-sell';
            html += `<tr>
                <td class="text-muted">${formatTime(t.exit_time || t.time)}</td>
                <td><strong>${t.symbol}</strong></td>
                <td><span class="badge ${badgeClass}">${t.side}</span></td>
                <td class="${pnlClass}">${pnl >= 0 ? '+' : ''}${pnl.toFixed(2)}</td>
                <td class="text-muted">${t.reason || '-'}</td>
            </tr>`;
        });
        
        html += '</table></div>';
        container.innerHTML = html;
    });
}

function updatePriceChart(market) {
    const history = market.price_history || {};
    const symbols = Object.keys(history);
    if (symbols.length === 0) return;
    
    const ctx = document.getElementById('priceChart').getContext('2d');
    
    if (priceChartInstance) {
        priceChartInstance.destroy();
    }
    
    const datasets = symbols.slice(0, 4).map((sym, i) => {
        const colors = ['#3b82f6', '#22c55e', '#eab308', '#a855f7'];
        const data = history[sym] || [];
        return {
            label: sym,
            data: data.map(d => d.price),
            borderColor: colors[i % colors.length],
            backgroundColor: colors[i % colors.length] + '20',
            borderWidth: 2,
            fill: false,
            tension: 0.3,
            pointRadius: 0,
        };
    });
    
    const labels = (history[symbols[0]] || []).map(d => {
        try { return new Date(d.time).toLocaleTimeString(); } catch { return ''; }
    });
    
    priceChartInstance = new Chart(ctx, {
        type: 'line',
        data: { labels, datasets },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    labels: { color: '#94a3b8', font: { size: 11 } }
                }
            },
            scales: {
                x: {
                    ticks: { color: '#64748b', maxTicksLimit: 10 },
                    grid: { color: '#1e293b' }
                },
                y: {
                    ticks: { color: '#64748b', callback: v => '$' + v.toFixed(0) },
                    grid: { color: '#1e293b' }
                }
            },
            interaction: {
                intersect: false,
                mode: 'index'
            }
        }
    });
}

async function controlBot(action) {
    const response = await fetchJSON('/api/bot/' + action);
    if (response && response.success) {
        showToast('Bot ' + action + 'ed successfully', 'success');
        refreshState();
    } else {
        showToast('Failed to ' + action + ' bot', 'error');
    }
}
</script>
""", "dashboard")
    
    def _get_trades_html(self) -> str:
        """Generate the trades history page."""
        return self._get_base_html("Trade History", """
<div class="section">
    <h2><i class="fas fa-exchange-alt text-blue"></i> Trade History</h2>
    <div class="card" id="tradeHistory">
        <div class="loading"></div>
    </div>
</div>

<div class="grid grid-3">
    <div class="card">
        <div class="card-title">Total Trades</div>
        <div class="card-value text-blue" id="totalTrades">0</div>
    </div>
    <div class="card">
        <div class="card-title">Win Rate</div>
        <div class="card-value text-green" id="winRate">0%</div>
    </div>
    <div class="card">
        <div class="card-title">Profit Factor</div>
        <div class="card-value text-yellow" id="profitFactor">0</div>
    </div>
</div>

<div class="section mt-4">
    <div style="display: flex; gap: 12px; align-items: center;" class="mb-4">
        <button class="btn btn-danger" onclick="resetHistory()">
            <i class="fas fa-trash"></i> Reset Trade History
        </button>
    </div>
</div>

<script>
async function updateDashboard() {
    const data = await fetchJSON('/api/trade_history');
    if (!data || !data.trades) {
        document.getElementById('tradeHistory').innerHTML = '<div class="text-muted">No trades yet</div>';
        return;
    }
    
    const trades = data.trades.slice().reverse();
    
    document.getElementById('totalTrades').textContent = trades.length;
    
    const wins = trades.filter(t => (t.pnl || 0) > 0).length;
    document.getElementById('winRate').textContent = trades.length > 0 ? (wins / trades.length * 100).toFixed(1) + '%' : '0%';
    
    const winningPnls = trades.filter(t => (t.pnl || 0) > 0).map(t => t.pnl);
    const losingPnls = trades.filter(t => (t.pnl || 0) <= 0).map(t => Math.abs(t.pnl));
    const avgWin = winningPnls.length > 0 ? winningPnls.reduce((a,b) => a+b, 0) / winningPnls.length : 0;
    const avgLoss = losingPnls.length > 0 ? losingPnls.reduce((a,b) => a+b, 0) / losingPnls.length : 0;
    document.getElementById('profitFactor').textContent = avgLoss > 0 ? (avgWin / avgLoss).toFixed(2) : '∞';
    
    if (trades.length === 0) {
        document.getElementById('tradeHistory').innerHTML = '<div class="text-muted">No trades yet. Start the bot to see trades.</div>';
        return;
    }
    
    let html = '<div class="table-container"><table>';
    html += '<tr><th>#</th><th>Time</th><th>Symbol</th><th>Side</th><th>Entry</th><th>Exit</th><th>PnL</th><th>PnL%</th><th>Hold Time</th><th>Reason</th></tr>';
    
    trades.forEach((t, i) => {
        const pnl = t.pnl || 0;
        const pnlPct = t.pnl_percent || 0;
        const badgeClass = t.side === 'LONG' ? 'badge-buy' : 'badge-sell';
        html += `<tr>
            <td class="text-muted">${trades.length - i}</td>
            <td class="text-muted">${formatDate(t.exit_time || t.time)}</td>
            <td><strong>${t.symbol}</strong></td>
            <td><span class="badge ${badgeClass}">${t.side}</span></td>
            <td>${formatPrice(t.entry_price)}</td>
            <td>${formatPrice(t.exit_price)}</td>
            <td class="${pnl >= 0 ? 'text-green' : 'text-red'}">${pnl >= 0 ? '+' : ''}${pnl.toFixed(2)}</td>
            <td class="${pnlPct >= 0 ? 'text-green' : 'text-red'}">${pnlPct >= 0 ? '+' : ''}${pnlPct.toFixed(2)}%</td>
            <td class="text-muted">${t.hold_time_hours ? t.hold_time_hours.toFixed(1) + 'h' : '-'}</td>
            <td class="text-muted">${t.reason || '-'}</td>
        </tr>`;
    });
    
    html += '</table></div>';
    document.getElementById('tradeHistory').innerHTML = html;
}

async function resetHistory() {
    if (!confirm('Reset all trade history? This cannot be undone.')) return;
    const response = await fetchJSON('/api/reset');
    if (response && response.success) {
        showToast('Trade history reset', 'success');
        refreshState();
    }
}
</script>
""", "trades")
    
    def _get_analytics_html(self) -> str:
        """Generate the analytics page."""
        return self._get_base_html("Analytics", """
<div class="section">
    <h2><i class="fas fa-chart-bar text-blue"></i> Performance Analytics</h2>
</div>

<div class="grid grid-3">
    <div class="card">
        <div class="card-title">Win Rate</div>
        <div class="card-value text-green" id="statsWinRate">-</div>
        <div class="progress-bar">
            <div class="progress-fill" id="winRateBar" style="width: 0%; background: var(--accent-green);"></div>
        </div>
    </div>
    <div class="card">
        <div class="card-title">Avg Win / Avg Loss</div>
        <div class="card-value text-blue" id="statsAvgWin">-</div>
        <div class="text-muted" style="font-size:12px" id="statsAvgLoss"></div>
    </div>
    <div class="card">
        <div class="card-title">Profit Factor</div>
        <div class="card-value text-yellow" id="statsProfitFactor">-</div>
    </div>
</div>

<div class="grid grid-2 mt-4">
    <div class="card">
        <h3>Best & Worst Trades</h3>
        <div id="bestWorstTrades">
            <div class="loading"></div>
        </div>
    </div>
    <div class="card">
        <h3>Strategy Performance</h3>
        <div id="strategyPerformance">
            <div class="loading"></div>
        </div>
    </div>
</div>

<div class="card mt-4">
    <h3>Performance Statistics</h3>
    <div id="detailedStats">
        <div class="loading"></div>
    </div>
</div>

<script>
async function updateDashboard() {
    const state = await fetchState();
    if (!state) return;
    
    const perf = state.performance || {};
    
    // Win Rate
    const winRate = perf.win_rate || 0;
    document.getElementById('statsWinRate').textContent = winRate + '%';
    document.getElementById('winRateBar').style.width = winRate + '%';
    
    // Avg Win/Loss
    document.getElementById('statsAvgWin').textContent = perf.avg_win !== undefined ? '$' + perf.avg_win.toFixed(2) : '-';
    document.getElementById('statsAvgLoss').textContent = perf.avg_loss !== undefined ? 'Avg Loss: $' + Math.abs(perf.avg_loss).toFixed(2) : '';
    
    // Profit Factor
    document.getElementById('statsProfitFactor').textContent = perf.profit_factor !== undefined ? perf.profit_factor : '-';
    
    // Best/Worst trades
    const trades = await fetchJSON('/api/trade_history');
    if (trades && trades.trades && trades.trades.length > 0) {
        const allTrades = trades.trades;
        const maxWin = Math.max(...allTrades.map(t => t.pnl || 0));
        const maxLoss = Math.min(...allTrades.map(t => t.pnl || 0));
        const bestTrade = allTrades.find(t => (t.pnl || 0) >= maxWin);
        const worstTrade = allTrades.find(t => (t.pnl || 0) <= maxLoss);
        
        let html = '<div class="table-container"><table>';
        html += '<tr><th></th><th>Symbol</th><th>PnL</th><th>Date</th></tr>';
        
        if (bestTrade) {
            html += `<tr>
                <td><span class="badge badge-profit">BEST</span></td>
                <td>${bestTrade.symbol}</td>
                <td class="text-green">+$${maxWin.toFixed(2)}</td>
                <td class="text-muted">${formatDate(bestTrade.exit_time)}</td>
            </tr>`;
        }
        
        if (worstTrade) {
            html += `<tr>
                <td><span class="badge badge-loss">WORST</span></td>
                <td>${worstTrade.symbol}</td>
                <td class="text-red">$${maxLoss.toFixed(2)}</td>
                <td class="text-muted">${formatDate(worstTrade.exit_time)}</td>
            </tr>`;
        }
        
        html += '</table></div>';
        document.getElementById('bestWorstTrades').innerHTML = html;
    } else {
        document.getElementById('bestWorstTrades').innerHTML = '<div class="text-muted">No trades yet</div>';
    }
    
    // Strategy Performance
    const intel = state.intelligence || {};
    const stratPerf = intel.strategy_performances || {};
    const stratKeys = Object.keys(stratPerf);
    
    if (stratKeys.length > 0) {
        let html = '<div class="table-container"><table>';
        html += '<tr><th>Strategy</th><th>Trades</th><th>Win Rate</th><th>PnL</th></tr>';
        stratKeys.forEach(name => {
            const p = stratPerf[name];
            html += `<tr>
                <td><strong>${name}</strong></td>
                <td>${p.trades}</td>
                <td class="${parseFloat(p.win_rate) >= 50 ? 'text-green' : 'text-red'}">${p.win_rate}</td>
                <td class="${p.pnl >= 0 ? 'text-green' : 'text-red'}">${p.pnl >= 0 ? '+' : ''}${p.pnl.toFixed(2)}</td>
            </tr>`;
        });
        html += '</table></div>';
        document.getElementById('strategyPerformance').innerHTML = html;
    } else {
        document.getElementById('strategyPerformance').innerHTML = '<div class="text-muted">No strategy data yet</div>';
    }
    
    // Detailed stats
    if (perf.total_trades !== undefined) {
        let html = '<div class="table-container"><table>';
        html += `<tr><td>Total Trades</td><td><strong>${perf.total_trades}</strong></td></tr>`;
        html += `<tr><td>Winning Trades</td><td><strong class="text-green">${perf.winning_trades || 0}</strong></td></tr>`;
        html += `<tr><td>Losing Trades</td><td><strong class="text-red">${perf.losing_trades || 0}</strong></td></tr>`;
        html += `<tr><td>Win Rate</td><td><strong>${perf.win_rate}%</strong></td></tr>`;
        html += `<tr><td>Avg Win</td><td><strong class="text-green">$${(perf.avg_win || 0).toFixed(2)}</strong></td></tr>`;
        html += `<tr><td>Avg Loss</td><td><strong class="text-red">$${Math.abs(perf.avg_loss || 0).toFixed(2)}</strong></td></tr>`;
        html += `<tr><td>Max Win</td><td><strong class="text-green">$${(perf.max_win || 0).toFixed(2)}</strong></td></tr>`;
        html += `<tr><td>Max Loss</td><td><strong class="text-red">$${(perf.max_loss || 0).toFixed(2)}</strong></td></tr>`;
        html += `<tr><td>Total PnL</td><td><strong class="${(perf.total_pnl || 0) >= 0 ? 'text-green' : 'text-red'}">$${(perf.total_pnl || 0).toFixed(2)}</strong></td></tr>`;
        html += `<tr><td>Profit Factor</td><td><strong>${perf.profit_factor !== undefined ? perf.profit_factor : 'N/A'}</strong></td></tr>`;
        html += '</table></div>';
        document.getElementById('detailedStats').innerHTML = html;
    } else {
        document.getElementById('detailedStats').innerHTML = '<div class="text-muted">No data yet. Run the bot to see statistics.</div>';
    }
}
</script>
""", "analytics")
    
    def _get_intelligence_html(self) -> str:
        """Generate the intelligence page."""
        return self._get_base_html("Intelligence", """
<div class="section">
    <h2><i class="fas fa-brain text-purple"></i> AI Intelligence</h2>
    <p class="text-muted">Self-adaptive learning engine that optimizes parameters automatically.</p>
</div>

<div class="grid grid-3">
    <div class="card">
        <div class="card-title">Adaptations</div>
        <div class="card-value text-purple" id="intelAdaptations">0</div>
    </div>
    <div class="card">
        <div class="card-title">Trades Analyzed</div>
        <div class="card-value text-blue" id="intelTrades">0</div>
    </div>
    <div class="card">
        <div class="card-title">Best Strategy</div>
        <div class="card-value text-green" id="intelBestStrategy">-</div>
    </div>
</div>

<div class="grid grid-2 mt-4">
    <div class="card">
        <h3>Current Parameters</h3>
        <div id="currentParams">
            <div class="loading"></div>
        </div>
    </div>
    <div class="card">
        <h3>Market Conditions</h3>
        <div id="marketConditions">
            <div class="loading"></div>
        </div>
    </div>
</div>

<div class="card mt-4">
    <h3>Symbol Performance</h3>
    <div id="symbolPerformance">
        <div class="loading"></div>
    </div>
</div>

<script>
async function updateDashboard() {
    const state = await fetchState();
    if (!state) return;
    
    const intel = state.intelligence || {};
    
    document.getElementById('intelAdaptations').textContent = intel.adaptations || 0;
    document.getElementById('intelTrades').textContent = intel.total_trades_learned || 0;
    document.getElementById('intelBestStrategy').textContent = intel.best_strategy || '-';
    
    // Current Parameters
    const params = intel.current_parameters || {};
    let paramHtml = '<div class="table-container"><table>';
    Object.entries(params).forEach(([key, val]) => {
        const displayKey = key.replace(/_/g, ' ').replace(/\\b\\w/g, c => c.toUpperCase());
        let displayVal = val;
        if (key.includes('percent') || key.includes('confidence')) {
            displayVal = (val * 100).toFixed(0) + '%';
        }
        paramHtml += `<tr><td>${displayKey}</td><td><strong>${displayVal}</strong></td></tr>`;
    });
    paramHtml += '</table></div>';
    document.getElementById('currentParams').innerHTML = paramHtml;
    
    // Market Conditions
    const conditions = intel.market_conditions || {};
    let condHtml = '<div class="table-container"><table>';
    Object.entries(conditions).forEach(([key, val]) => {
        if (key !== 'last_regime_change') {
            const displayKey = key.replace(/_/g, ' ').replace(/\\b\\w/g, c => c.toUpperCase());
            const colorClass = val === 'bullish' ? 'text-green' : (val === 'bearish' ? 'text-red' : 'text-yellow');
            condHtml += `<tr><td>${displayKey}</td><td><strong class="${colorClass}">${val}</strong></td></tr>`;
        }
    });
    condHtml += '</table></div>';
    document.getElementById('marketConditions').innerHTML = condHtml;
    
    // Symbol Performance
    const symPerf = intel.symbol_performances || {};
    const symKeys = Object.keys(symPerf);
    
    if (symKeys.length > 0) {
        let html = '<div class="table-container"><table>';
        html += '<tr><th>Symbol</th><th>Trades</th><th>Win Rate</th><th>Total PnL</th></tr>';
        symKeys.forEach(sym => {
            const p = symPerf[sym];
            const winRate = parseFloat(p.win_rate) || 0;
            html += `<tr>
                <td><strong>${sym}</strong></td>
                <td>${p.trades}</td>
                <td class="${winRate >= 50 ? 'text-green' : 'text-red'}">${p.win_rate}</td>
                <td class="${p.pnl >= 0 ? 'text-green' : 'text-red'}">${p.pnl >= 0 ? '+' : ''}${p.pnl.toFixed(2)}</td>
            </tr>`;
        });
        html += '</table></div>';
        document.getElementById('symbolPerformance').innerHTML = html;
    } else {
        document.getElementById('symbolPerformance').innerHTML = '<div class="text-muted">No data yet. Need at least 3 trades per symbol.</div>';
    }
}
</script>
""", "intelligence")
    
    def _get_backtest_html(self) -> str:
        """Generate the backtest page."""
        return self._get_base_html("Backtest", """
<div class="section">
    <h2><i class="fas fa-flask text-blue"></i> Backtesting Engine</h2>
    <p class="text-muted">Test your strategy on historical data before deploying live.</p>
</div>

<div class="grid grid-2">
    <div class="card">
        <h3>Backtest Parameters</h3>
        <div class="form-group">
            <label>Strategy</label>
            <select id="btStrategy" class="form-select">
                <option value="enhanced_macd_rsi">Enhanced MACD + RSI</option>
                <option value="trend_following">Trend Following</option>
                <option value="mean_reversion">Mean Reversion</option>
            </select>
        </div>
        <div class="form-group">
            <label>Symbols (comma-separated)</label>
            <input type="text" id="btSymbols" class="form-input" value="BTC/USDT,ETH/USDT" />
        </div>
        <div class="form-group">
            <label>Timeframe</label>
            <select id="btTimeframe" class="form-select">
                <option value="1m">1 minute</option>
                <option value="5m">5 minutes</option>
                <option value="15m">15 minutes</option>
                <option value="1h" selected>1 hour</option>
                <option value="4h">4 hours</option>
                <option value="1d">1 day</option>
            </select>
        </div>
        <div class="form-group">
            <label>Initial Capital (USD)</label>
            <input type="number" id="btCapital" class="form-input" value="10000" />
        </div>
        <div class="form-group">
            <label>Min Confidence</label>
            <input type="number" id="btConfidence" class="form-input" value="0.5" step="0.05" min="0" max="1" />
        </div>
        <button class="btn btn-primary" onclick="runBacktest()">
            <i class="fas fa-play"></i> Run Backtest
        </button>
        <span id="btStatus" class="text-muted" style="margin-left:12px;"></span>
    </div>

    <div class="card">
        <h3>Results</h3>
        <div id="btResults">
            <div class="text-muted">Run a backtest to see results.</div>
        </div>
    </div>
</div>

<script>
async function runBacktest() {
    const status = document.getElementById('btStatus');
    const results = document.getElementById('btResults');
    status.textContent = 'Running...';
    status.className = 'text-yellow';
    results.innerHTML = '<div class="loading"></div>';

    const payload = {
        strategy: document.getElementById('btStrategy').value,
        symbols: document.getElementById('btSymbols').value.split(',').map(s => s.trim()).filter(Boolean),
        timeframe: document.getElementById('btTimeframe').value,
        initial_capital: parseFloat(document.getElementById('btCapital').value || '10000'),
        min_confidence: parseFloat(document.getElementById('btConfidence').value || '0.5'),
    };

    try {
        const resp = await fetch('/api/backtest/run', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        const data = await resp.json();
        if (!resp.ok || !data.success) {
            throw new Error(data.message || 'Backtest failed');
        }
        const r = data.result || {};
        const winRate = r.overall_win_rate || 0;
        status.textContent = 'Completed';
        status.className = 'text-green';
        results.innerHTML = `
            <div class=\"grid grid-3\">
                <div class=\"card\">
                    <div class=\"card-title\">Win Rate</div>
                    <div class=\"card-value text-green\">${winRate.toFixed(1)}%</div>
                </div>
                <div class=\"card\">
                    <div class=\"card-title\">Total PnL</div>
                    <div class=\"card-value ${(r.total_pnl || 0) >= 0 ? 'text-green' : 'text-red'}\">$${(r.total_pnl || 0).toFixed(2)}</div>
                </div>
                <div class=\"card\">
                    <div class=\"card-title\">ROI</div>
                    <div class=\"card-value text-blue\">${(r.roi || 0).toFixed(2)}%</div>
                </div>
            </div>
            <div class=\"table-container\" style=\"margin-top:12px;\">
                <table>
                    <tr><th>Symbol</th><th>Trades</th><th>Wins</th><th>Win Rate</th><th>PnL</th></tr>
                    ${(r.per_symbol || []).map(s => `
                        <tr>
                            <td><strong>${s.symbol}</strong></td>
                            <td>${s.trades}</td>
                            <td>${s.wins}</td>
                            <td class=\"${s.win_rate >= 50 ? 'text-green' : 'text-red'}\">${s.win_rate.toFixed(1)}%</td>
                            <td class=\"${s.pnl >= 0 ? 'text-green' : 'text-red'}\">${s.pnl >= 0 ? '+' : ''}$${s.pnl.toFixed(2)}</td>
                        </tr>
                    `).join('')}
                </table>
            </div>
        `;
    } catch (e) {
        status.textContent = 'Error';
        status.className = 'text-red';
        results.innerHTML = `<div class=\"alert alert-warning\">${e.message}</div>`;
    }
}
</script>
""", "backtest")
    
    def _get_config_html(self) -> str:
        """Generate the configuration page."""
        return self._get_base_html("Configuration", """
<div class="section">
    <h2><i class="fas fa-cog text-blue"></i> Configuration</h2>
</div>

<div class="grid grid-2">
    <div class="card">
        <h3>Exchange Settings</h3>
        <div id="exchangeConfig">
            <div class="loading"></div>
        </div>
    </div>
    <div class="card">
        <h3>Trading Settings</h3>
        <div id="tradingConfig">
            <div class="loading"></div>
        </div>
    </div>
</div>

<div class="grid grid-2 mt-4">
    <div class="card">
        <h3>Strategy Settings</h3>
        <div id="strategyConfig">
            <div class="loading"></div>
        </div>
    </div>
    <div class="card">
        <h3>Risk Management</h3>
        <div id="riskConfig">
            <div class="loading"></div>
        </div>
    </div>
</div>

<div class="card mt-4">
    <h3>Tracked Symbols</h3>
    <div id="symbolsConfig">
        <div class="loading"></div>
    </div>
    <div class="flex mt-4">
        <input type="text" id="newSymbol" class="form-input" placeholder="e.g., ADA/USDT" style="max-width:200px;">
        <button class="btn btn-primary btn-sm" onclick="addSymbol()">
            <i class="fas fa-plus"></i> Add
        </button>
    </div>
</div>

<script>
async function updateDashboard() {
    const state = await fetchState();
    if (!state) return;
    
    const cfg = state.config || {};
    
    // Exchange Config
    const exch = cfg.exchange || {};
    document.getElementById('exchangeConfig').innerHTML = `
        <div class="table-container"><table>
            <tr><td>Exchange</td><td><strong>${exch.name || 'binance'}</strong></td></tr>
            <tr><td>Network</td><td><strong class="${exch.testnet ? 'text-yellow' : 'text-green'}">${exch.testnet ? 'TESTNET' : 'MAINNET'}</strong></td></tr>
            <tr><td>API Key</td><td><strong>${exch.has_api_key ? '✅ Configured' : '❌ Not set'}</strong></td></tr>
        </table></div>
    `;
    
    // Trading Config
    const trading = cfg.trading || {};
    document.getElementById('tradingConfig').innerHTML = `
        <div class="table-container"><table>
            <tr><td>Timeframe</td><td><strong>${trading.timeframe || '1h'}</strong></td></tr>
            <tr><td>Max Positions</td><td><strong>${trading.max_positions || 3}</strong></td></tr>
            <tr><td>Position Size</td><td><strong>${trading.position_size_percent || 10}%</strong></td></tr>
            <tr><td>Stop Loss</td><td><strong>${trading.stop_loss_percent || 3}%</strong></td></tr>
            <tr><td>Take Profit</td><td><strong>${trading.take_profit_percent || 6}%</strong></td></tr>
            <tr><td>Trailing Stop</td><td><strong>${trading.trailing_stop_percent || 1.5}%</strong></td></tr>
        </table></div>
    `;
    
    // Strategy Config
    const strat = cfg.strategy || {};
    const availableStrats = strat.available || [];
    const currentStrat = strat.name || 'enhanced_macd_rsi';
    
    let stratHtml = '<div class="table-container"><table>';
    stratHtml += '<tr><td>Active Strategy</td><td><strong>' + currentStrat + '</strong></td></tr>';
    stratHtml += '<tr><td>Available</td><td>' + availableStrats.map(s => 
        `<span class="badge ${s === currentStrat ? 'badge-buy' : 'badge-hold'}">${s}</span>`
    ).join(' ') + '</td></tr>';
    stratHtml += '</table></div>';
    
    stratHtml += '<div class="mt-4"><label class="form-group">Switch Strategy:</label>' +
        '<select class="form-select" onchange="switchStrategy(this.value)" style="max-width:250px;">' +
        availableStrats.map(s => `<option value="${s}" ${s === currentStrat ? 'selected' : ''}>${s}</option>`).join('') +
        '</select></div>';
    
    document.getElementById('strategyConfig').innerHTML = stratHtml;
    
    // Risk Config
    const risk = cfg.risk_management || {};
    document.getElementById('riskConfig').innerHTML = `
        <div class="table-container"><table>
            <tr><td>Max Daily Loss</td><td><strong>${risk.max_daily_loss_percent || 5}%</strong></td></tr>
            <tr><td>Max Drawdown</td><td><strong>${risk.max_drawdown_percent || 15}%</strong></td></tr>
            <tr><td>Min Volume 24h</td><td><strong>$${((risk.min_volume_24h_usd || 1000000)).toLocaleString()}</strong></td></tr>
        </table></div>
    `;
    
    // Symbols
    const symbols = state?.bot?.symbols || [];
    let symHtml = '<div class="flex" style="flex-wrap:wrap;gap:8px;">';
    symbols.forEach(s => {
        symHtml += `<span class="badge badge-buy" style="padding:6px 12px;font-size:13px;">
            ${s}
            <button onclick="removeSymbol('${s}')" style="background:none;border:none;color:var(--text-muted);cursor:pointer;margin-left:6px;">&times;</button>
        </span>`;
    });
    symHtml += '</div>';
    document.getElementById('symbolsConfig').innerHTML = symHtml;
}

async function switchStrategy(name) {
    const response = await fetchJSON('/api/config/strategy', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ strategy: name })
    });
    if (response && response.success) {
        showToast('Switched to ' + name, 'success');
        refreshState();
    }
}

async function addSymbol() {
    const input = document.getElementById('newSymbol');
    const symbol = input.value.trim().toUpperCase();
    if (!symbol || !symbol.includes('/')) {
        showToast('Invalid symbol format (e.g., BTC/USDT)', 'error');
        return;
    }
    
    const response = await fetchJSON('/api/symbols/add', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ symbol })
    });
    
    if (response && response.success) {
        showToast('Added ' + symbol, 'success');
        input.value = '';
        refreshState();
    } else {
        showToast(response?.message || 'Failed to add symbol', 'error');
    }
}

async function removeSymbol(symbol) {
    const response = await fetchJSON('/api/symbols/remove', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ symbol })
    });
    
    if (response && response.success) {
        showToast('Removed ' + symbol, 'success');
        refreshState();
    }
}

async function fetchJSON(url, options = {}) {
    try {
        const response = await fetch(url, options);
        return await response.json();
    } catch (e) {
        return null;
    }
}
</script>
""", "config")


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="🌐 Crypto Hack Bot - Web Dashboard",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--port", "-p", type=int, default=5000, help="Port to run the server on")
    parser.add_argument("--host", "-H", type=str, default="127.0.0.1", help="Host to bind to")
    parser.add_argument("--open", "-o", action="store_true", help="Open browser automatically")
    parser.add_argument("--debug", "-d", action="store_true", help="Enable debug mode")
    return parser.parse_args()


def _get_local_ip() -> str:
    """Get local LAN IP address for mobile access."""
    try:
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except:
        return "127.0.0.1"


def main():
    """Start the web dashboard server."""
    args = parse_args()
    local_ip = _get_local_ip()
    
    access_url = "127.0.0.1" if args.host == "0.0.0.0" else args.host
    print(f"""
╔═══════════════════════════════════════════════════╗
║     🌐 CRYPTO HACK BOT - WEB DASHBOARD            ║
╠═══════════════════════════════════════════════════╣
║  Windows:  http://{access_url}:{args.port:<5}                   ║
║  Mobile:   http://{local_ip}:{args.port:<5}                   ║
║  API:      http://{access_url}:{args.port:<5}/api/state        ║
╚═══════════════════════════════════════════════════╝
    """)
    
    # Handle signals for graceful shutdown
    import signal
    def signal_handler(sig, frame):
        print("\n[WebDashboard] Shutting down...")
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    
    # Create server
    server = HTTPServer((args.host, args.port), DashboardHandler)
    
    # Open browser if requested
    if args.open:
        webbrowser.open(f"http://{args.host}:{args.port}")
    
    print(f"  📊 Dashboard: http://{args.host}:{args.port}")
    print(f"  🔌 API:       http://{args.host}:{args.port}/api/state")
    print(f"  📝 Status:    {'Debug' if args.debug else 'Normal'} mode")
    print(f"\n  Press Ctrl+C to stop the server.\n")
    
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[WebDashboard] Server stopped.")
        server.server_close()


if __name__ == "__main__":
    main()