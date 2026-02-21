"""
Telegram notification system for trade events.
"""

import logging
import asyncio
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class TelegramNotifier:
    """Send trade notifications via Telegram."""

    def __init__(self, bot_token: str, chat_id: str, config: dict = None):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.config = config or {}
        self.enabled = bool(bot_token and chat_id)

        if not self.enabled:
            logger.warning("Telegram notifications disabled (missing token/chat_id)")

    async def _send(self, text: str):
        """Send a message via Telegram Bot API."""
        if not self.enabled:
            return
        try:
            import urllib.request
            import urllib.parse
            import json

            url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
            data = urllib.parse.urlencode({
                "chat_id": self.chat_id,
                "text": text,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            }).encode()

            req = urllib.request.Request(url, data=data)
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, urllib.request.urlopen, req)
            logger.debug("Telegram notification sent")
        except Exception as e:
            logger.error(f"Failed to send Telegram notification: {e}")

    def send_sync(self, text: str):
        """Synchronous send wrapper."""
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                asyncio.ensure_future(self._send(text))
            else:
                loop.run_until_complete(self._send(text))
        except RuntimeError:
            asyncio.run(self._send(text))

    async def trade_opened(self, symbol: str, side: str, amount: float,
                           price: float, cost_usd: float):
        """Notify about a new trade."""
        if not self.config.get("on_trade", True):
            return
        emoji = "🟢" if side == "buy" else "🔴"
        await self._send(
            f"{emoji} <b>Trade Copied</b>\n\n"
            f"<b>{side.upper()}</b> {amount:.6f} {symbol}\n"
            f"Price: ${price:,.2f}\n"
            f"Value: ${cost_usd:,.2f}\n"
            f"Time: {datetime.now(timezone.utc).strftime('%H:%M:%S UTC')}"
        )

    async def trade_closed(self, symbol: str, side: str, amount: float,
                           price: float, pnl: float):
        """Notify about a closed trade."""
        if not self.config.get("on_trade", True):
            return
        emoji = "💰" if pnl >= 0 else "💸"
        pnl_text = f"+${pnl:,.2f}" if pnl >= 0 else f"-${abs(pnl):,.2f}"
        await self._send(
            f"{emoji} <b>Position Closed</b>\n\n"
            f"{symbol} — {side.upper()}\n"
            f"Amount: {amount:.6f}\n"
            f"Exit Price: ${price:,.2f}\n"
            f"P&L: <b>{pnl_text}</b>\n"
            f"Time: {datetime.now(timezone.utc).strftime('%H:%M:%S UTC')}"
        )

    async def error(self, message: str):
        """Notify about an error."""
        if not self.config.get("on_error", True):
            return
        await self._send(f"⚠️ <b>Error</b>\n\n{message}")

    async def kill_switch(self, reason: str):
        """Notify about kill switch activation."""
        if not self.config.get("on_kill_switch", True):
            return
        await self._send(
            f"🚨 <b>KILL SWITCH ACTIVATED</b>\n\n"
            f"Reason: {reason}\n"
            f"All copying stopped. Manual intervention required.\n"
            f"Time: {datetime.now(timezone.utc).strftime('%H:%M:%S UTC')}"
        )

    async def daily_summary(self, stats: dict):
        """Send daily P&L summary."""
        if not self.config.get("on_daily_summary", True):
            return
        pnl = stats.get("realized_pnl", 0)
        emoji = "📈" if pnl >= 0 else "📉"
        pnl_text = f"+${pnl:,.2f}" if pnl >= 0 else f"-${abs(pnl):,.2f}"
        await self._send(
            f"{emoji} <b>Daily Summary</b>\n\n"
            f"P&L: <b>{pnl_text}</b>\n"
            f"Trades: {stats.get('trades_count', 0)}\n"
            f"Wins: {stats.get('wins', 0)} | "
            f"Losses: {stats.get('losses', 0)}\n"
            f"Win Rate: {stats.get('win_rate', 0):.0f}%"
        )

    async def startup(self, mode: str, leader_exchange: str,
                      follower_exchange: str):
        """Notify about bot startup."""
        await self._send(
            f"🤖 <b>Copy Trader Started</b>\n\n"
            f"Mode: <b>{mode.upper()}</b>\n"
            f"Leader: {leader_exchange}\n"
            f"Follower: {follower_exchange}\n"
            f"Time: {datetime.now(timezone.utc).strftime('%H:%M:%S UTC')}"
        )
