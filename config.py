"""
Configuration module for the crypto trading bot.
"""
import os
import json
from typing import Dict, Any

# Default configuration
DEFAULT_CONFIG = {
    # Exchange settings
    "exchange": {
        "name": "binance",
        "api_key": "",
        "api_secret": "",
        "testnet": True,
        "rate_limit": 1200,
    },

    # Trading settings
    "trading": {
        "symbols": ["BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT"],
        "timeframe": "1h",
        "max_positions": 3,
        "position_size_percent": 10,
        "stop_loss_percent": 3.0,
        "take_profit_percent": 6.0,
        "trailing_stop_percent": 1.5,
    },

    # Strategy settings
    "strategy": {
        "name": "enhanced_macd_rsi",
        "macd": {"fast": 12, "slow": 26, "signal": 9, "oversold": -150, "overbought": 150},
        "rsi": {"period": 14, "oversold": 30, "overbought": 70},
        "bb": {"period": 20, "std_dev": 2.0},
        "ema": {"short": 9, "medium": 21, "long": 50},
    },

    # Risk management
    "risk_management": {
        "max_daily_loss_percent": 5.0,
        "max_drawdown_percent": 15.0,
        "min_volume_24h_usd": 1000000,
        "correlation_threshold": 0.7,
        "profit_taking_days": 7,
    },

    # Schedule settings
    "schedule": {
        "check_interval_minutes": 15,
        "backtest_mode": False,
        "backtest_start": "2024-01-01",
        "backtest_end": "2024-12-31",
        "initial_capital": 10000,
    },

    # Logging settings
    "logging": {
        "level": "INFO",
        "file": "trading_bot.log",
        "detailed_trades": True,
    },
}


class Config:
    """Configuration manager for the trading bot."""

    def __init__(self, config_path: str = None):
        import copy
        self.config = copy.deepcopy(DEFAULT_CONFIG)
        if config_path and os.path.exists(config_path):
            self.load_from_file(config_path)
        self._apply_env_overrides()

    def load_from_file(self, path: str):
        try:
            with open(path, 'r') as f:
                file_config = json.load(f)
            self._deep_update(self.config, file_config)
            print(f"[Config] Loaded configuration from {path}")
        except Exception as e:
            print(f"[Config] Warning: Could not load config from {path}: {e}")

    def _deep_update(self, base: Dict, update: Dict):
        for key, value in update.items():
            if key in base and isinstance(base[key], dict) and isinstance(value, dict):
                self._deep_update(base[key], value)
            else:
                base[key] = value

    def _apply_env_overrides(self):
        env_map = {
            "EXCHANGE_API_KEY": ("exchange", "api_key"),
            "EXCHANGE_API_SECRET": ("exchange", "api_secret"),
            "EXCHANGE_NAME": ("exchange", "name"),
        }
        for env_var, config_path in env_map.items():
            value = os.environ.get(env_var)
            if value:
                section, key = config_path
                if section in self.config and isinstance(self.config[section], dict):
                    self.config[section][key] = value

    def get(self, *keys):
        """Get a nested config value by keys. e.g. config.get("exchange", "name")"""
        value = self.config
        for key in keys:
            if isinstance(value, dict):
                value = value.get(key)
                if value is None:
                    return None
            else:
                return None
        return value

    def get_with_default(self, *keys_and_default):
        """Get config with a default value. The last argument is the default.
        e.g. config.get_with_default("schedule", "check_interval_minutes", 15)
        """
        if len(keys_and_default) < 2:
            return None
        
        # Separate path keys from default value
        path_keys = list(keys_and_default[:-1])
        default_val = keys_and_default[-1]
        
        value = self.config
        for key in path_keys:
            if isinstance(value, dict):
                value = value.get(key)
                if value is None:
                    return default_val
            else:
                return default_val
        
        return value if value is not None else default_val

    def set(self, *keys, value):
        target = self.config
        for key in keys[:-1]:
            if key not in target or not isinstance(target[key], dict):
                target[key] = {}
            target = target[key]
        target[keys[-1]] = value

    def save(self, path: str):
        with open(path, 'w') as f:
            json.dump(self.config, f, indent=4)
        print(f"[Config] Saved configuration to {path}")

    def to_dict(self) -> Dict[str, Any]:
        return self.config


# Singleton config instance
config = Config()