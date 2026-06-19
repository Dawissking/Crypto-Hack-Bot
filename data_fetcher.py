"""
Data fetcher module for the crypto trading bot.
Fetches real-time and historical market data from exchanges.
"""
import time
import json
import hashlib
import hmac
import urllib.request
import urllib.parse
import ssl
from typing import List, Dict, Optional, Tuple
from datetime import datetime, timedelta
from config import config


class ExchangeAPI:
    """Base class for exchange API interactions."""
    
    def __init__(self):
        self.name = config.get("exchange", "name")
        self.api_key = config.get("exchange", "api_key")
        self.api_secret = config.get("exchange", "api_secret")
        self.testnet = config.get("exchange", "testnet")
        self.base_url = self._get_base_url()
        self.last_request_time = 0
        self.rate_limit = config.get("exchange", "rate_limit")
    
    def _format_symbol(self, symbol: str) -> str:
        """Convert symbol format: BTC/USDT -> BTCUSDT for Binance API."""
        return symbol.replace("/", "").replace("-", "")
    
    def _format_symbol_back(self, symbol: str) -> str:
        """Convert symbol back if needed."""
        # Binance uses BTCUSDT, so just return as-is
        return symbol
    
    def _get_base_url(self) -> str:
        """Get the base URL for the exchange API."""
        urls = {
            "binance": {
                "main": "https://api.binance.com",
                "testnet": "https://testnet.binance.vision"
            },
            "kucoin": {
                "main": "https://api.kucoin.com",
                "testnet": "https://openapi-sandbox.kucoin.com"
            },
        }
        exchange_urls = urls.get(self.name, urls["binance"])
        return exchange_urls["testnet"] if self.testnet else exchange_urls["main"]
    
    def _rate_limit_wait(self):
        """Ensure we don't exceed rate limits."""
        elapsed = time.time() - self.last_request_time
        min_interval = 60.0 / max(self.rate_limit, 1)
        if elapsed < min_interval:
            time.sleep(min_interval - elapsed)
        self.last_request_time = time.time()
    
    def _request(self, endpoint: str, params: Dict = None, signed: bool = False) -> Dict:
        """Make an HTTP request to the exchange API."""
        self._rate_limit_wait()
        
        url = f"{self.base_url}{endpoint}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        
        if signed and self.api_key and self.api_secret:
            timestamp = int(time.time() * 1000)
            query_string = f"timestamp={timestamp}"
            if params:
                query_string += "&" + urllib.parse.urlencode(params)
            signature = hmac.new(
                self.api_secret.encode('utf-8'),
                query_string.encode('utf-8'),
                hashlib.sha256
            ).hexdigest()
            url += f"&signature={signature}" if "?" in url else f"?{query_string}&signature={signature}"
        
        req = urllib.request.Request(url)
        if self.api_key:
            req.add_header("X-MBX-APIKEY", self.api_key)
        
        context = ssl._create_unverified_context()
        try:
            with urllib.request.urlopen(req, context=context, timeout=30) as response:
                return json.loads(response.read().decode())
        except urllib.error.HTTPError as e:
            error_body = e.read().decode() if e.fp else str(e)
            print(f"[DataFetcher] HTTP Error {e.code}: {error_body}")
            return {"error": str(e), "code": e.code}
        except Exception as e:
            print(f"[DataFetcher] Request error: {e}")
            return {"error": str(e)}
    
    def get_server_time(self) -> int:
        """Get server time in milliseconds."""
        data = self._request("/api/v3/time")
        return data.get("serverTime", int(time.time() * 1000))
    
    def get_exchange_info(self) -> Dict:
        """Get exchange trading rules and symbol information."""
        return self._request("/api/v3/exchangeInfo")
    
    def get_ticker_price(self, symbol: str) -> Optional[float]:
        """Get current price for a symbol."""
        data = self._request("/api/v3/ticker/price", {"symbol": symbol.replace("/", "")})
        return float(data.get("price", 0)) if "price" in data else None
    
    def get_klines(self, symbol: str, interval: str = "1h", 
                   limit: int = 100) -> List[Dict]:
        """
        Get candlestick/kline data.
        
        Returns list of dicts with keys:
        time, open, high, low, close, volume
        """
        params = {
            "symbol": symbol.replace("/", ""),
            "interval": interval,
            "limit": limit
        }
        data = self._request("/api/v3/klines", params)
        
        if isinstance(data, list):
            klines = []
            for k in data:
                klines.append({
                    "time": k[0],
                    "open": float(k[1]),
                    "high": float(k[2]),
                    "low": float(k[3]),
                    "close": float(k[4]),
                    "volume": float(k[5]),
                })
            return klines
        return []
    
    def get_24hr_ticker(self, symbol: str) -> Dict:
        """Get 24-hour ticker statistics."""
        return self._request("/api/v3/ticker/24hr", {"symbol": symbol.replace("/", "")})
    
    def get_order_book(self, symbol: str, limit: int = 20) -> Dict:
        """Get order book for a symbol."""
        return self._request("/api/v3/depth", {"symbol": symbol.replace("/", ""), "limit": limit})
    
    def get_account_info(self) -> Dict:
        """Get account information (requires API key)."""
        return self._request("/api/v3/account", signed=True)
    
    def get_balances(self) -> Dict[str, float]:
        """Get non-zero balances from account."""
        account = self.get_account_info()
        balances = {}
        if "balances" in account:
            for bal in account["balances"]:
                free = float(bal["free"])
                locked = float(bal["locked"])
                total = free + locked
                if total > 0:
                    balances[bal["asset"]] = total
        return balances
    
    def create_order(self, symbol: str, side: str, order_type: str, 
                     quantity: float, price: float = None) -> Dict:
        """Create an order on the exchange."""
        params = {
            "symbol": symbol,
            "side": side.upper(),
            "type": order_type.upper(),
            "quantity": quantity,
        }
        if price and order_type.upper() == "LIMIT":
            params["price"] = price
            params["timeInForce"] = "GTC"
        
        return self._request("/api/v3/order", params, signed=True)
    
    def create_market_buy(self, symbol: str, quote_quantity: float) -> Dict:
        """Create a market buy order using quote quantity."""
        params = {
            "symbol": symbol,
            "side": "BUY",
            "type": "MARKET",
            "quoteOrderQty": quote_quantity,
        }
        return self._request("/api/v3/order", params, signed=True)
    
    def create_market_sell(self, symbol: str, quantity: float) -> Dict:
        """Create a market sell order."""
        params = {
            "symbol": symbol,
            "side": "SELL",
            "type": "MARKET",
            "quantity": quantity,
        }
        return self._request("/api/v3/order", params, signed=True)
    
    def cancel_order(self, symbol: str, order_id: int) -> Dict:
        """Cancel an existing order."""
        params = {
            "symbol": symbol,
            "orderId": order_id,
        }
        return self._request("/api/v3/order", params, signed=True)
    
    def get_open_orders(self, symbol: str = None) -> List[Dict]:
        """Get all open orders."""
        params = {}
        if symbol:
            params["symbol"] = symbol
        data = self._request("/api/v3/openOrders", params, signed=True)
        return data if isinstance(data, list) else []
    
    def get_order_status(self, symbol: str, order_id: int) -> Dict:
        """Check order status."""
        params = {
            "symbol": symbol,
            "orderId": order_id,
        }
        return self._request("/api/v3/order", params, signed=True)


class DataFetcher:
    """Main data fetcher that provides market data."""
    
    def __init__(self):
        self.exchange = ExchangeAPI()
        self.cache = {}
        self.cache_timeout = 60  # seconds
    
    def _get_cached(self, key: str) -> Optional[any]:
        """Get cached data if not expired."""
        if key in self.cache:
            data, timestamp = self.cache[key]
            if time.time() - timestamp < self.cache_timeout:
                return data
        return None
    
    def _set_cache(self, key: str, data: any):
        """Cache data with timestamp."""
        self.cache[key] = (data, time.time())
    
    def get_current_price(self, symbol: str) -> Optional[float]:
        """Get current price for a symbol."""
        cache_key = f"price_{symbol}"
        cached = self._get_cached(cache_key)
        if cached is not None:
            return cached
        
        price = self.exchange.get_ticker_price(symbol)
        if price:
            self._set_cache(cache_key, price)
        return price
    
    def get_historical_data(self, symbol: str, interval: str = "1h", 
                           limit: int = 100) -> List[Dict]:
        """Get historical candlestick data."""
        cache_key = f"klines_{symbol}_{interval}_{limit}"
        cached = self._get_cached(cache_key)
        if cached is not None:
            return cached
        
        klines = self.exchange.get_klines(symbol, interval, limit)
        if klines:
            self._set_cache(cache_key, klines)
        return klines
    
    def get_market_overview(self, symbols: List[str] = None) -> Dict[str, Dict]:
        """Get overview of multiple symbols."""
        if symbols is None:
            symbols = config.get("trading", "symbols")
        
        overview = {}
        for symbol in symbols:
            try:
                price = self.get_current_price(symbol)
                ticker = self.exchange.get_24hr_ticker(symbol)
                overview[symbol] = {
                    "symbol": symbol,
                    "price": price,
                    "price_change_24h": float(ticker.get("priceChangePercent", 0)),
                    "volume_24h": float(ticker.get("volume", 0)),
                    "high_24h": float(ticker.get("highPrice", 0)),
                    "low_24h": float(ticker.get("lowPrice", 0)),
                    "timestamp": datetime.now().isoformat(),
                }
            except Exception as e:
                print(f"[DataFetcher] Error fetching {symbol}: {e}")
        
        return overview
    
    def get_multi_timeframe_data(self, symbol: str, 
                                 timeframes: List[str] = None) -> Dict[str, List[Dict]]:
        """Get data for multiple timeframes."""
        if timeframes is None:
            timeframes = ["15m", "1h", "4h", "1d"]
        
        data = {}
        for tf in timeframes:
            data[tf] = self.get_historical_data(symbol, tf, 100)
        return data
    
    def get_order_book_snapshot(self, symbol: str, depth: int = 20) -> Dict:
        """Get order book snapshot."""
        return self.exchange.get_order_book(symbol, depth)
    
    def calculate_market_sentiment(self, symbol: str) -> Dict:
        """
        Calculate basic market sentiment based on order book and recent trades.
        Returns a sentiment score between -1 (bearish) and 1 (bullish).
        """
        try:
            # Get order book
            order_book = self.get_order_book_snapshot(symbol)
            
            if "bids" not in order_book or "asks" not in order_book:
                return {"sentiment": "neutral", "score": 0, "bid_volume": 0, "ask_volume": 0, "bid_ask_ratio": 0, "price_change_24h": 0}
            
            # Calculate bid/ask volume
            bid_volume = sum(float(b[1]) for b in order_book["bids"][:10])
            ask_volume = sum(float(a[1]) for a in order_book["asks"][:10])
            
            total_volume = bid_volume + ask_volume
            if total_volume == 0:
                return {"sentiment": "neutral", "score": 0, "bid_volume": 0, "ask_volume": 0, "bid_ask_ratio": 0, "price_change_24h": 0}
            
            # Sentiment based on bid/ask ratio
            bid_ratio = bid_volume / total_volume
            sentiment_score = (bid_ratio - 0.5) * 2  # -1 to 1
            
            # Get 24h ticker for additional context
            ticker = self.exchange.get_24hr_ticker(symbol)
            price_change = float(ticker.get("priceChangePercent", 0))
            
            # Combine signals
            combined_score = (sentiment_score * 0.6) + (min(max(price_change / 10, -1), 1) * 0.4)
            
            sentiment = "bullish" if combined_score > 0.2 else ("bearish" if combined_score < -0.2 else "neutral")
            
            return {
                "sentiment": sentiment,
                "score": round(combined_score, 3),
                "bid_volume": bid_volume,
                "ask_volume": ask_volume,
                "bid_ask_ratio": round(bid_ratio, 3),
                "price_change_24h": price_change,
            }
        except Exception as e:
            print(f"[DataFetcher] Error calculating sentiment for {symbol}: {e}")
            return {"sentiment": "neutral", "score": 0}


# Singleton instance
data_fetcher = DataFetcher()