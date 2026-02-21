"""
Exchange wrapper using ccxt for multi-exchange support.
Handles all API interactions with exchanges.
"""

import ccxt
import logging
from typing import Optional

logger = logging.getLogger(__name__)

SUPPORTED_EXCHANGES = {
    "binance": ccxt.binance,
    "bybit": ccxt.bybit,
    "okx": ccxt.okx,
    "mexc": ccxt.mexc,
    "gateio": ccxt.gateio,
    "kucoin": ccxt.kucoin,
    "bitget": ccxt.bitget,
}


class ExchangeClient:
    """Unified exchange interface powered by ccxt."""

    def __init__(self, exchange_id: str, api_key: str, api_secret: str,
                 subaccount: Optional[str] = None, sandbox: bool = False):
        exchange_id = exchange_id.lower()
        if exchange_id not in SUPPORTED_EXCHANGES:
            raise ValueError(
                f"Unsupported exchange: {exchange_id}. "
                f"Supported: {', '.join(SUPPORTED_EXCHANGES.keys())}"
            )

        config = {
            "apiKey": api_key,
            "secret": api_secret,
            "enableRateLimit": True,
            "options": {"defaultType": "spot"},
        }
        if subaccount:
            config["headers"] = {"X-MBX-APIKEY": api_key}
            if exchange_id == "bybit":
                config["options"]["subaccount"] = subaccount

        self.exchange = SUPPORTED_EXCHANGES[exchange_id](config)
        self.exchange_id = exchange_id

        if sandbox:
            self.exchange.set_sandbox_mode(True)
            logger.info(f"[{exchange_id}] Sandbox mode enabled")

        logger.info(f"[{exchange_id}] Exchange client initialized")

    def get_open_positions(self) -> list:
        """Fetch all open positions (spot balances with value)."""
        try:
            balance = self.exchange.fetch_balance()
            positions = []
            for currency, amount in balance.get("total", {}).items():
                if amount and amount > 0 and currency != "USDT":
                    positions.append({
                        "symbol": f"{currency}/USDT",
                        "amount": amount,
                        "side": "long",
                    })
            return positions
        except Exception as e:
            logger.error(f"[{self.exchange_id}] Failed to fetch positions: {e}")
            raise

    def get_open_orders(self, symbol: Optional[str] = None) -> list:
        """Fetch open orders."""
        try:
            return self.exchange.fetch_open_orders(symbol)
        except Exception as e:
            logger.error(f"[{self.exchange_id}] Failed to fetch orders: {e}")
            raise

    def get_ticker(self, symbol: str) -> dict:
        """Get current price for a symbol."""
        try:
            return self.exchange.fetch_ticker(symbol)
        except Exception as e:
            logger.error(f"[{self.exchange_id}] Failed to fetch ticker {symbol}: {e}")
            raise

    def place_market_order(self, symbol: str, side: str, amount: float) -> dict:
        """Place a market order."""
        try:
            order = self.exchange.create_order(
                symbol=symbol,
                type="market",
                side=side,
                amount=amount,
            )
            logger.info(
                f"[{self.exchange_id}] Market {side} {amount} {symbol} "
                f"→ order {order['id']}"
            )
            return order
        except Exception as e:
            logger.error(
                f"[{self.exchange_id}] Failed to place {side} order "
                f"for {amount} {symbol}: {e}"
            )
            raise

    def place_limit_order(self, symbol: str, side: str, amount: float,
                          price: float) -> dict:
        """Place a limit order."""
        try:
            order = self.exchange.create_order(
                symbol=symbol,
                type="limit",
                side=side,
                amount=amount,
                price=price,
            )
            logger.info(
                f"[{self.exchange_id}] Limit {side} {amount} {symbol} "
                f"@ {price} → order {order['id']}"
            )
            return order
        except Exception as e:
            logger.error(
                f"[{self.exchange_id}] Failed to place limit {side} order: {e}"
            )
            raise

    def cancel_order(self, order_id: str, symbol: str) -> dict:
        """Cancel an order."""
        try:
            result = self.exchange.cancel_order(order_id, symbol)
            logger.info(f"[{self.exchange_id}] Cancelled order {order_id}")
            return result
        except Exception as e:
            logger.error(f"[{self.exchange_id}] Failed to cancel {order_id}: {e}")
            raise

    def cancel_all_orders(self, symbol: Optional[str] = None) -> list:
        """Cancel all open orders."""
        try:
            orders = self.get_open_orders(symbol)
            results = []
            for order in orders:
                r = self.cancel_order(order["id"], order["symbol"])
                results.append(r)
            logger.info(f"[{self.exchange_id}] Cancelled {len(results)} orders")
            return results
        except Exception as e:
            logger.error(f"[{self.exchange_id}] Failed to cancel all orders: {e}")
            raise

    def get_balance(self, currency: str = "USDT") -> float:
        """Get balance for a specific currency."""
        try:
            balance = self.exchange.fetch_balance()
            return balance.get("free", {}).get(currency, 0.0)
        except Exception as e:
            logger.error(f"[{self.exchange_id}] Failed to fetch balance: {e}")
            raise
