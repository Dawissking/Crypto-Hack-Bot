# 🤖 Crypto Hack Bot - Autonomous Crypto Trading Bot

**Version:** 1.0.0  
**Description:** An autonomous cryptocurrency trading bot that analyzes market data and trades automatically to generate profits.

## 🚀 Features

- **Fully Autonomous** - Runs 24/7, analyzing markets and executing trades automatically
- **Multi-Strategy Analysis** - Combines 3 powerful trading strategies:
  - **Enhanced MACD/RSI** - MACD crossovers + RSI overbought/oversold + Bollinger Bands
  - **Trend Following** - Multiple EMA analysis with pullback entries
  - **Mean Reversion** - Bollinger Bands + RSI extreme detection
- **Real-time Market Data** - Connects to Binance (or other exchanges) for live prices
- **Advanced Risk Management**:
  - Stop-loss and take-profit on every trade
  - Trailing stops to lock in profits
  - Maximum drawdown protection
  - Daily loss limits
  - Position sizing based on confidence
- **Backtesting Engine** - Test strategies on historical data
- **Simulation Mode** - Test with simulated price movements
- **Detailed Logging** - Tracks every trade, signal, and portfolio change
- **No External Dependencies** - Uses only Python standard library

## 📋 Requirements

- Python 3.8 or higher
- Internet connection (for live mode)
- No external packages required!

## 🔧 Installation

```bash
# Clone or download the project
cd crypto_trading_bot

# Make sure you have Python 3.8+
python --version
```

## 🎮 Usage

### Démarrer le dashboard (Windows + Mobile)
```bash
python web_dashboard.py --host 0.0.0.0 --port 5000
```

Ou double-cliquez sur `start_dashboard.bat`.
Accès :
- Windows : `http://localhost:5000` ou `http://127.0.0.1:5000`
- Mobile : `http://192.168.1.8:5000` (adresse IP de votre réseau WiFi)

### Run Simulation (for testing)
```bash
python main.py --simulate
```

### Run Backtest
```bash
python main.py --backtest
```

### Show Status (without running)
```bash
python main.py --status
```

### Custom Configuration
```bash
python main.py --config my_config.json
```

### Custom Trading Pairs
```bash
python main.py --symbols BTC/USDT,ETH/USDT,SOL/USDT
```

### Select Strategy
```bash
python main.py --strategy enhanced_macd_rsi
python main.py --strategy trend_following
python main.py --strategy mean_reversion
```

### Change Timeframe
```bash
python main.py --timeframe 1h
python main.py --timeframe 15m
python main.py --timeframe 4h
```

### Set Check Interval
```bash
python main.py --interval 5  # Check every 5 minutes
```

### Reset Trade History
```bash
python main.py --reset
```

## 📁 Project Structure

```
crypto_trading_bot/
├── main.py            # Entry point with CLI interface
├── bot.py             # Main bot orchestration logic
├── config.py          # Configuration management
├── data_fetcher.py    # Market data fetching (Binance API)
├── indicators.py      # Technical indicators (RSI, MACD, BB, etc.)
├── strategies.py      # Trading strategies (3 strategies + manager)
├── risk_manager.py    # Risk management & position tracking
├── intelligence.py    # Self-adaptive AI optimization
├── alerts.py          # Email + desktop notifications
├── exporter.py        # CSV/JSON trade export
├── backtest_engine.py # Advanced backtesting & strategy comparison
├── live_executor.py   # Live trade execution
├── web_dashboard.py   # Web UI + API server
├── install.bat        # Windows installation script
├── start_dashboard.bat # Quick start dashboard
├── requirements.txt   # Dependencies
└── README.md          # This file
```

## ⚙️ Configuration

Edit `config.py` or create a custom JSON config file:

```json
{
  "exchange": {
    "name": "binance",
    "api_key": "YOUR_API_KEY",
    "api_secret": "YOUR_API_SECRET",
    "testnet": true
  },
  "trading": {
    "symbols": ["BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT"],
    "timeframe": "1h",
    "max_positions": 3,
    "position_size_percent": 10,
    "stop_loss_percent": 3.0,
    "take_profit_percent": 6.0,
    "trailing_stop_percent": 1.5
  },
  "strategy": {
    "name": "enhanced_macd_rsi"
  },
  "risk_management": {
    "max_daily_loss_percent": 5.0,
    "max_drawdown_percent": 15.0,
    "min_volume_24h_usd": 1000000
  }
}
```

## 🔐 API Keys

To trade on a real exchange, you need API keys:

1. Create an account on Binance (or your preferred exchange)
2. Go to API Management and create a new API key
3. Enable trading permissions only (no withdrawal)
4. Set the environment variables:
   ```bash
   export EXCHANGE_API_KEY="your_api_key"
   export EXCHANGE_API_SECRET="your_api_secret"
   ```
   
Or edit the config file directly. **Always use testnet first!**

## 🧪 Testing

### Quick Test with Simulation
```bash
python main.py --simulate
```

This runs 100 trading cycles with simulated price data to verify everything works.

### Backtest on Historical Data
```bash
python main.py --backtest
```

Tests strategies against historical market data and reports performance.

## 📊 Trading Strategies

### 1. Enhanced MACD/RSI (Default)
- **MACD**: Detects trend changes via histogram and crossovers
- **RSI**: Identifies overbought/oversold conditions
- **Bollinger Bands**: Mean reversion and volatility analysis
- **EMAs**: Trend confirmation with golden/death cross detection
- **Volume**: Confirms signal strength

### 2. Trend Following
- Multi-timeframe EMA alignment (20, 50, 100)
- Enters on pullbacks within the trend
- RSI divergence for entry timing

### 3. Mean Reversion
- Bollinger Band extremes
- RSI extreme values
- ATR-based position sizing

## ⚠️ Disclaimer

**This bot is for educational purposes only.** Cryptocurrency trading carries significant risk. Never trade with money you cannot afford to lose. Past performance does not guarantee future results. Always test thoroughly on testnet/simulation before using real funds.

## 📝 License

MIT License - Use at your own risk.

## 📱 Mobile Installation

### Android (APK)
1. Install Node.js, npm, Java JDK 17 and Android SDK.
2. From the project root, run:
   ```powershell
   .\mobile\build-apk.ps1 -Setup
   .\mobile\build-apk.ps1 -Sync -Build
   ```
3. The APK is generated at `android/app/build/outputs/apk/debug/app-debug.apk`.
4. Transfer it to your phone and install it.

### iOS (IPA / TestFlight)
1. Install Xcode on macOS.
2. Run:
   ```bash
   cd crypto_trading_bot/mobile
   npm install @capacitor/core @capacitor/cli
   npx cap add ios
   npx cap sync
   ```
3. Open the iOS project in Xcode and archive or run on a connected device.

### PWA
The dashboard is also installable directly from the browser thanks to `manifest.json`.
Open `http://<your-ip>:5000` on your phone and use the browser "Add to Home screen" option.
