"""
Risk management — stop loss, take profit, kill switch, position limits.
"""

import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class RiskManager:
    """Manages risk controls for copy trading."""

    def __init__(self, config: dict, db=None):
        self.config = config
        self.db = db
        self.killed = False
        self.kill_reason = None
        self.starting_balance = None
        self.daily_loss = 0.0

        # Extract settings
        risk = config.get("risk_management", {})
        copy = config.get("copy_settings", {})

        self.max_drawdown_pct = risk.get("max_drawdown_pct", 15.0)
        self.max_daily_loss = risk.get("max_daily_loss_usd", 500)
        self.override_sl = risk.get("override_sl", False)
        self.stop_loss_pct = risk.get("stop_loss_pct", 5.0)
        self.override_tp = risk.get("override_tp", False)
        self.take_profit_pct = risk.get("take_profit_pct", 10.0)
        self.max_position_usd = copy.get("max_position_usd", 1000)
        self.max_total_usd = copy.get("max_total_usd", 5000)
        self.max_positions = copy.get("max_positions", 10)
        self.allowed_pairs = set(copy.get("allowed_pairs", []))
        self.blocked_pairs = set(copy.get("blocked_pairs", []))

        logger.info(
            f"Risk manager initialized: max_drawdown={self.max_drawdown_pct}%, "
            f"max_daily_loss=${self.max_daily_loss}, "
            f"max_position=${self.max_position_usd}"
        )

    def set_starting_balance(self, balance: float):
        """Set the starting balance for drawdown calculation."""
        self.starting_balance = balance
        logger.info(f"Starting balance set: ${balance:,.2f}")

    def activate_kill_switch(self, reason: str):
        """Activate the kill switch — stops all copying."""
        self.killed = True
        self.kill_reason = reason
        if self.db:
            self.db.log_event("kill_switch", reason)
        logger.critical(f"🚨 KILL SWITCH ACTIVATED: {reason}")

    def deactivate_kill_switch(self):
        """Manually deactivate kill switch."""
        self.killed = False
        self.kill_reason = None
        if self.db:
            self.db.log_event("kill_switch_reset", "Manual reset")
        logger.info("Kill switch deactivated")

    def is_killed(self) -> bool:
        return self.killed

    def can_open_position(self, symbol: str, cost_usd: float,
                          current_positions: int,
                          current_exposure: float) -> tuple:
        """
        Check if a new position is allowed.
        Returns (allowed: bool, reason: str).
        """
        if self.killed:
            return False, f"Kill switch active: {self.kill_reason}"

        # Check blocked pairs
        if symbol in self.blocked_pairs:
            return False, f"{symbol} is blocked"

        # Check allowed pairs (if whitelist is set)
        if self.allowed_pairs and symbol not in self.allowed_pairs:
            return False, f"{symbol} not in allowed pairs"

        # Check position count
        if current_positions >= self.max_positions:
            return False, f"Max positions reached ({self.max_positions})"

        # Check single position size
        if cost_usd > self.max_position_usd:
            return False, (
                f"Position ${cost_usd:,.2f} exceeds max "
                f"${self.max_position_usd:,.2f}"
            )

        # Check total exposure
        if current_exposure + cost_usd > self.max_total_usd:
            return False, (
                f"Total exposure ${current_exposure + cost_usd:,.2f} "
                f"exceeds max ${self.max_total_usd:,.2f}"
            )

        return True, "OK"

    def check_drawdown(self, current_balance: float) -> bool:
        """Check if max drawdown has been hit. Returns True if kill switch should trigger."""
        if self.starting_balance is None or self.starting_balance == 0:
            return False

        drawdown_pct = ((self.starting_balance - current_balance)
                        / self.starting_balance * 100)

        if drawdown_pct >= self.max_drawdown_pct:
            self.activate_kill_switch(
                f"Max drawdown {self.max_drawdown_pct}% reached "
                f"(current: {drawdown_pct:.1f}%)"
            )
            return True
        return False

    def check_daily_loss(self, loss: float) -> bool:
        """Track daily losses. Returns True if kill switch should trigger."""
        self.daily_loss += abs(loss)
        if self.daily_loss >= self.max_daily_loss:
            self.activate_kill_switch(
                f"Max daily loss ${self.max_daily_loss} reached "
                f"(current: ${self.daily_loss:,.2f})"
            )
            return True
        return False

    def calculate_stop_loss(self, entry_price: float, side: str) -> float:
        """Calculate stop loss price."""
        if not self.override_sl:
            return None
        if side == "buy":
            return entry_price * (1 - self.stop_loss_pct / 100)
        return entry_price * (1 + self.stop_loss_pct / 100)

    def calculate_take_profit(self, entry_price: float, side: str) -> float:
        """Calculate take profit price."""
        if not self.override_tp:
            return None
        if side == "buy":
            return entry_price * (1 + self.take_profit_pct / 100)
        return entry_price * (1 - self.take_profit_pct / 100)

    def scale_amount(self, leader_amount: float, leader_price: float) -> float:
        """Scale the position size according to config."""
        copy = self.config.get("copy_settings", {})
        mode = copy.get("scale_mode", "percentage")
        value = copy.get("scale_value", 1.0)

        if mode == "percentage":
            scaled = leader_amount * value
        elif mode == "fixed_multiplier":
            scaled = leader_amount * value
        else:
            scaled = leader_amount

        # Cap at max position size
        cost = scaled * leader_price
        if cost > self.max_position_usd:
            scaled = self.max_position_usd / leader_price
            logger.info(
                f"Scaled down to {scaled:.6f} "
                f"(max position ${self.max_position_usd})"
            )

        return scaled

    def reset_daily(self):
        """Reset daily loss counter."""
        self.daily_loss = 0.0
        logger.info("Daily loss counter reset")
