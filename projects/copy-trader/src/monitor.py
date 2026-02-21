"""
Leader position monitor — watches the leader's account for changes.
"""

import logging
import time
from typing import Optional

logger = logging.getLogger(__name__)


class PositionMonitor:
    """Monitors leader's positions and detects changes."""

    def __init__(self, exchange_client):
        self.exchange = exchange_client
        self.last_positions = {}  # symbol -> {amount, side}
        self.initialized = False

    def snapshot(self) -> dict:
        """Take a snapshot of current positions."""
        positions = self.exchange.get_open_positions()
        snapshot = {}
        for pos in positions:
            symbol = pos["symbol"]
            snapshot[symbol] = {
                "amount": pos["amount"],
                "side": pos["side"],
            }
        return snapshot

    def detect_changes(self) -> dict:
        """
        Compare current positions to last snapshot.
        Returns dict with 'opened', 'closed', 'increased', 'decreased' lists.
        """
        current = self.snapshot()
        changes = {
            "opened": [],     # new positions
            "closed": [],     # positions fully closed
            "increased": [],  # position size increased
            "decreased": [],  # position size decreased (partial close)
        }

        if not self.initialized:
            self.last_positions = current
            self.initialized = True
            logger.info(
                f"Monitor initialized with {len(current)} positions: "
                f"{list(current.keys())}"
            )
            return changes

        # Check for new or changed positions
        for symbol, pos in current.items():
            if symbol not in self.last_positions:
                changes["opened"].append({
                    "symbol": symbol,
                    "amount": pos["amount"],
                    "side": pos["side"],
                })
                logger.info(
                    f"New position detected: {pos['side']} "
                    f"{pos['amount']} {symbol}"
                )
            else:
                old_amount = self.last_positions[symbol]["amount"]
                new_amount = pos["amount"]
                # Use 1% threshold to avoid noise from fees/rounding
                if new_amount > old_amount * 1.01:
                    changes["increased"].append({
                        "symbol": symbol,
                        "old_amount": old_amount,
                        "new_amount": new_amount,
                        "delta": new_amount - old_amount,
                        "side": pos["side"],
                    })
                    logger.info(
                        f"Position increased: {symbol} "
                        f"{old_amount} → {new_amount}"
                    )
                elif new_amount < old_amount * 0.99:
                    changes["decreased"].append({
                        "symbol": symbol,
                        "old_amount": old_amount,
                        "new_amount": new_amount,
                        "delta": old_amount - new_amount,
                        "side": pos["side"],
                    })
                    logger.info(
                        f"Position decreased: {symbol} "
                        f"{old_amount} → {new_amount}"
                    )

        # Check for closed positions
        for symbol, pos in self.last_positions.items():
            if symbol not in current:
                changes["closed"].append({
                    "symbol": symbol,
                    "amount": pos["amount"],
                    "side": pos["side"],
                })
                logger.info(f"Position closed: {symbol}")

        self.last_positions = current
        return changes

    def get_position(self, symbol: str) -> Optional[dict]:
        """Get a specific position."""
        return self.last_positions.get(symbol)

    def get_all_positions(self) -> dict:
        """Get all tracked positions."""
        return self.last_positions.copy()

    def get_position_count(self) -> int:
        return len(self.last_positions)

    def get_total_symbols(self) -> list:
        return list(self.last_positions.keys())
