"""
Core copy-trading logic — orchestrates monitoring, execution, and risk.
"""

import asyncio
import logging
import time
from datetime import datetime, timezone

from .exchange import ExchangeClient
from .monitor import PositionMonitor
from .risk import RiskManager
from .db import TradeDB
from .notifier import TelegramNotifier

logger = logging.getLogger(__name__)


class DryRunExchange:
    """Simulated exchange for paper trading."""

    def __init__(self, exchange_id: str):
        self.exchange_id = exchange_id
        self.balance = 10000.0  # start with $10k
        self.positions = {}
        self.order_counter = 0

    def get_open_positions(self):
        return [
            {"symbol": s, "amount": p["amount"], "side": p["side"]}
            for s, p in self.positions.items()
        ]

    def get_ticker(self, symbol):
        # In dry run, we'd normally fetch real prices
        # For demo, return a mock
        return {"last": 100.0, "bid": 99.95, "ask": 100.05}

    def place_market_order(self, symbol, side, amount):
        self.order_counter += 1
        price = 100.0  # mock
        order_id = f"DRY-{self.order_counter}"

        if side == "buy":
            self.positions[symbol] = {
                "amount": self.positions.get(symbol, {}).get("amount", 0) + amount,
                "side": "long",
            }
            self.balance -= amount * price
        elif side == "sell":
            if symbol in self.positions:
                self.positions[symbol]["amount"] -= amount
                if self.positions[symbol]["amount"] <= 0:
                    del self.positions[symbol]
            self.balance += amount * price

        logger.info(f"[DRY RUN] {side.upper()} {amount} {symbol} @ ~${price}")
        return {
            "id": order_id,
            "symbol": symbol,
            "side": side,
            "amount": amount,
            "price": price,
            "cost": amount * price,
            "status": "filled",
        }

    def get_balance(self, currency="USDT"):
        return self.balance

    def cancel_all_orders(self, symbol=None):
        return []


class CopyTrader:
    """Main copy trading engine."""

    def __init__(self, config: dict):
        self.config = config
        self.mode = config.get("mode", "dry_run")
        self.running = False

        # Initialize database
        self.db = TradeDB()

        # Initialize risk manager
        self.risk = RiskManager(config, self.db)

        # Initialize exchanges
        if self.mode == "live":
            leader_cfg = config["leader"]
            follower_cfg = config["follower"]

            self.leader_exchange = ExchangeClient(
                exchange_id=leader_cfg["exchange"],
                api_key=leader_cfg["api_key"],
                api_secret=leader_cfg["api_secret"],
                subaccount=leader_cfg.get("subaccount"),
            )
            self.follower_exchange = ExchangeClient(
                exchange_id=follower_cfg["exchange"],
                api_key=follower_cfg["api_key"],
                api_secret=follower_cfg["api_secret"],
                subaccount=follower_cfg.get("subaccount"),
            )
        else:
            logger.info("🧪 DRY RUN MODE — no real trades will be executed")
            self.leader_exchange = DryRunExchange("leader")
            self.follower_exchange = DryRunExchange("follower")

        # Initialize monitor
        self.monitor = PositionMonitor(self.leader_exchange)

        # Initialize notifier
        tg_cfg = config.get("notifications", {}).get("telegram", {})
        self.notifier = TelegramNotifier(
            bot_token=tg_cfg.get("bot_token", ""),
            chat_id=tg_cfg.get("chat_id", ""),
            config=config.get("notifications", {}),
        )

        # Polling interval
        self.poll_interval = config.get("polling", {}).get(
            "interval_seconds", 2
        )

        logger.info(
            f"CopyTrader initialized | Mode: {self.mode} | "
            f"Poll interval: {self.poll_interval}s"
        )

    async def start(self):
        """Start the copy trading loop."""
        self.running = True
        self.db.log_event("start", f"Mode: {self.mode}")

        # Set starting balance for drawdown tracking
        balance = self.follower_exchange.get_balance("USDT")
        self.risk.set_starting_balance(balance)

        # Notify startup
        leader_name = self.config.get("leader", {}).get("exchange", "unknown")
        follower_name = self.config.get("follower", {}).get("exchange", "unknown")
        await self.notifier.startup(self.mode, leader_name, follower_name)

        logger.info("=" * 50)
        logger.info("  COPY TRADER STARTED")
        logger.info(f"  Mode: {self.mode.upper()}")
        logger.info(f"  Balance: ${balance:,.2f}")
        logger.info("=" * 50)

        # Main loop
        cycle = 0
        while self.running:
            try:
                cycle += 1
                await self._poll_cycle(cycle)
                await asyncio.sleep(self.poll_interval)
            except KeyboardInterrupt:
                logger.info("Interrupted by user")
                break
            except Exception as e:
                logger.error(f"Error in poll cycle: {e}", exc_info=True)
                await self.notifier.error(f"Poll cycle error: {e}")
                await asyncio.sleep(5)  # back off on errors

        await self.stop()

    async def stop(self):
        """Stop the copy trader."""
        self.running = False
        self.db.log_event("stop", "Copy trader stopped")
        logger.info("Copy trader stopped")

    async def kill(self, reason: str = "Manual kill"):
        """Emergency stop — kill switch."""
        self.risk.activate_kill_switch(reason)
        await self.notifier.kill_switch(reason)

        # Cancel all follower orders
        try:
            self.follower_exchange.cancel_all_orders()
            logger.info("All follower orders cancelled")
        except Exception as e:
            logger.error(f"Failed to cancel orders: {e}")

        self.running = False

    async def _poll_cycle(self, cycle: int):
        """Single polling cycle — check for changes and act."""
        if self.risk.is_killed():
            if cycle % 30 == 0:  # log every 30 cycles
                logger.warning(
                    f"Kill switch active: {self.risk.kill_reason}"
                )
            return

        # Detect changes in leader positions
        changes = self.monitor.detect_changes()

        # Process new positions
        for pos in changes["opened"]:
            await self._handle_open(pos)

        # Process increased positions
        for pos in changes["increased"]:
            await self._handle_increase(pos)

        # Process closed positions
        for pos in changes["closed"]:
            await self._handle_close(pos)

        # Process decreased positions
        for pos in changes["decreased"]:
            await self._handle_decrease(pos)

        # Periodic drawdown check (every 30 cycles)
        if cycle % 30 == 0:
            balance = self.follower_exchange.get_balance("USDT")
            self.risk.check_drawdown(balance)

    async def _handle_open(self, pos: dict):
        """Handle a new position from the leader."""
        symbol = pos["symbol"]
        amount = pos["amount"]
        side = "buy" if pos["side"] == "long" else "sell"

        # Get current price
        try:
            ticker = self.follower_exchange.get_ticker(symbol)
            price = ticker["last"]
        except Exception:
            price = 0
            logger.warning(f"Couldn't get price for {symbol}, using 0")

        cost_usd = amount * price if price else 0

        # Scale the amount
        scaled_amount = self.risk.scale_amount(amount, price) if price else amount

        # Check risk
        positions = self.db.get_open_positions()
        current_exposure = sum(p.get("cost_usd", 0) for p in positions)
        allowed, reason = self.risk.can_open_position(
            symbol, scaled_amount * price if price else 0,
            len(positions), current_exposure
        )

        if not allowed:
            logger.warning(f"Skipping {symbol}: {reason}")
            self.db.log_trade(
                symbol=symbol, side=side, amount=scaled_amount,
                price=price, status="skipped", notes=reason,
            )
            return

        # Execute the trade
        try:
            order = self.follower_exchange.place_market_order(
                symbol, side, scaled_amount
            )
            fill_price = order.get("price", price)
            fill_cost = order.get("cost", scaled_amount * fill_price)

            # Log to database
            self.db.log_trade(
                symbol=symbol, side=side, amount=scaled_amount,
                price=fill_price, cost_usd=fill_cost,
                order_id=order.get("id"),
            )
            self.db.update_position(
                symbol=symbol, side=side, entry_price=fill_price,
                amount=scaled_amount, cost_usd=fill_cost,
            )

            # Notify
            await self.notifier.trade_opened(
                symbol, side, scaled_amount, fill_price, fill_cost
            )

            logger.info(
                f"✅ Copied: {side.upper()} {scaled_amount} {symbol} "
                f"@ ${fill_price:,.2f}"
            )
        except Exception as e:
            logger.error(f"Failed to copy {side} {symbol}: {e}")
            await self.notifier.error(
                f"Failed to copy {side} {scaled_amount} {symbol}: {e}"
            )

    async def _handle_increase(self, pos: dict):
        """Handle a position size increase."""
        # Treat like a new buy for the delta
        await self._handle_open({
            "symbol": pos["symbol"],
            "amount": pos["delta"],
            "side": pos["side"],
        })

    async def _handle_close(self, pos: dict):
        """Handle a closed position — sell on follower."""
        symbol = pos["symbol"]
        side = "sell" if pos["side"] == "long" else "buy"

        # Get our tracked position
        db_positions = self.db.get_open_positions()
        our_pos = next(
            (p for p in db_positions if p["symbol"] == symbol), None
        )

        if not our_pos:
            logger.warning(f"Leader closed {symbol} but we don't have it")
            return

        amount = our_pos["amount"]

        try:
            ticker = self.follower_exchange.get_ticker(symbol)
            price = ticker["last"]
        except Exception:
            price = 0

        try:
            order = self.follower_exchange.place_market_order(
                symbol, side, amount
            )
            fill_price = order.get("price", price)

            # Calculate P&L
            entry_price = our_pos.get("entry_price", 0)
            if entry_price and fill_price:
                if pos["side"] == "long":
                    pnl = (fill_price - entry_price) * amount
                else:
                    pnl = (entry_price - fill_price) * amount
            else:
                pnl = 0

            # Log
            self.db.log_trade(
                symbol=symbol, side=side, amount=amount,
                price=fill_price, cost_usd=amount * fill_price,
                order_id=order.get("id"), pnl=pnl,
            )
            self.db.remove_position(symbol)
            self.db.update_daily_pnl(pnl, pnl >= 0)

            # Check daily loss
            if pnl < 0:
                self.risk.check_daily_loss(abs(pnl))

            await self.notifier.trade_closed(
                symbol, side, amount, fill_price, pnl
            )

            logger.info(
                f"✅ Closed: {symbol} @ ${fill_price:,.2f} | "
                f"P&L: {'+'if pnl>=0 else ''}{pnl:,.2f}"
            )
        except Exception as e:
            logger.error(f"Failed to close {symbol}: {e}")
            await self.notifier.error(f"Failed to close {symbol}: {e}")

    async def _handle_decrease(self, pos: dict):
        """Handle a partial position close."""
        await self._handle_close({
            "symbol": pos["symbol"],
            "amount": pos["delta"],
            "side": pos["side"],
        })

    def get_status(self) -> dict:
        """Get current bot status."""
        positions = self.db.get_open_positions()
        stats = self.db.get_trade_stats()
        daily = self.db.get_daily_pnl()
        return {
            "mode": self.mode,
            "running": self.running,
            "killed": self.risk.is_killed(),
            "kill_reason": self.risk.kill_reason,
            "open_positions": len(positions),
            "positions": positions,
            "today_pnl": daily.get("realized_pnl", 0),
            "today_trades": daily.get("trades_count", 0),
            "total_pnl": stats.get("total_pnl", 0),
            "total_trades": stats.get("total_trades", 0),
            "win_rate": stats.get("win_rate", 0),
        }
