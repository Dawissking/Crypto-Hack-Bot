"""
Trade export module for the crypto trading bot.
Supports CSV, JSON exports.
"""
import os
import json
import csv
from typing import Dict, List, Optional
from datetime import datetime
from risk_manager import risk_manager


class TradeExporter:
    """Exports trade history and performance data."""
    
    def export_trades_csv(self, filepath: str = None) -> str:
        if not filepath:
            filepath = f"trades_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        
        trades = risk_manager.closed_positions
        if not trades:
            return ""
        
        fieldnames = [
            "timestamp", "symbol", "side", "entry_price", "exit_price",
            "pnl", "pnl_percent", "hold_time_hours", "reason"
        ]
        
        try:
            with open(filepath, 'w', newline='', encoding='utf-8') as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                for t in trades:
                    row = {k: t.get(k, "") for k in fieldnames}
                    row["timestamp"] = t.get("exit_time", t.get("time", ""))
                    writer.writerow(row)
            return filepath
        except Exception as e:
            print(f"[Exporter] CSV export failed: {e}")
            return ""
    
    def export_trades_json(self, filepath: str = None) -> str:
        if not filepath:
            filepath = f"trades_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump({
                    "exported_at": datetime.now().isoformat(),
                    "total_trades": len(risk_manager.closed_positions),
                    "trades": risk_manager.closed_positions,
                }, f, indent=2, default=str)
            return filepath
        except Exception as e:
            print(f"[Exporter] JSON export failed: {e}")
            return ""
    
    def export_performance_summary(self, filepath: str = None) -> str:
        if not filepath:
            filepath = f"performance_summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        
        stats = risk_manager.get_performance_stats()
        portfolio = risk_manager.get_portfolio_summary()
        
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump({
                    "exported_at": datetime.now().isoformat(),
                    "performance": stats,
                    "portfolio": portfolio,
                }, f, indent=2, default=str)
            return filepath
        except Exception as e:
            print(f"[Exporter] Performance export failed: {e}")
            return ""


# Singleton
exporter = TradeExporter()