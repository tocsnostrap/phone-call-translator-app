"""
SQLite trade logging and P&L tracking.
"""

import sqlite3
import json
import logging
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)

DB_PATH = "copy_trader.db"


class TradeDB:
    """SQLite database for trade logging and P&L tracking."""

    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._init_tables()
        logger.info(f"Trade database initialized: {db_path}")

    def _init_tables(self):
        cursor = self.conn.cursor()
        cursor.executescript("""
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                symbol TEXT NOT NULL,
                side TEXT NOT NULL,
                amount REAL NOT NULL,
                price REAL,
                cost_usd REAL,
                order_id TEXT,
                leader_order_id TEXT,
                status TEXT DEFAULT 'executed',
                pnl REAL DEFAULT 0,
                notes TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS positions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT UNIQUE NOT NULL,
                side TEXT NOT NULL,
                entry_price REAL NOT NULL,
                amount REAL NOT NULL,
                cost_usd REAL NOT NULL,
                opened_at TEXT NOT NULL,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS daily_pnl (
                date TEXT PRIMARY KEY,
                realized_pnl REAL DEFAULT 0,
                trades_count INTEGER DEFAULT 0,
                wins INTEGER DEFAULT 0,
                losses INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                event_type TEXT NOT NULL,
                details TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE INDEX IF NOT EXISTS idx_trades_symbol ON trades(symbol);
            CREATE INDEX IF NOT EXISTS idx_trades_timestamp ON trades(timestamp);
            CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type);
        """)
        self.conn.commit()

    def log_trade(self, symbol: str, side: str, amount: float,
                  price: float = None, cost_usd: float = None,
                  order_id: str = None, leader_order_id: str = None,
                  status: str = "executed", notes: str = None) -> int:
        """Log a trade execution."""
        now = datetime.now(timezone.utc).isoformat()
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT INTO trades (timestamp, symbol, side, amount, price,
                              cost_usd, order_id, leader_order_id, status, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (now, symbol, side, amount, price, cost_usd,
              order_id, leader_order_id, status, notes))
        self.conn.commit()
        trade_id = cursor.lastrowid
        logger.info(f"Logged trade #{trade_id}: {side} {amount} {symbol} @ {price}")
        return trade_id

    def update_position(self, symbol: str, side: str, entry_price: float,
                        amount: float, cost_usd: float):
        """Update or insert a position."""
        now = datetime.now(timezone.utc).isoformat()
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT INTO positions (symbol, side, entry_price, amount, cost_usd, opened_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(symbol) DO UPDATE SET
                amount = ?,
                cost_usd = ?,
                updated_at = ?
        """, (symbol, side, entry_price, amount, cost_usd, now, now,
              amount, cost_usd, now))
        self.conn.commit()

    def remove_position(self, symbol: str):
        """Remove a closed position."""
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM positions WHERE symbol = ?", (symbol,))
        self.conn.commit()

    def get_open_positions(self) -> list:
        """Get all tracked open positions."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM positions ORDER BY opened_at DESC")
        return [dict(row) for row in cursor.fetchall()]

    def update_daily_pnl(self, pnl: float, is_win: bool):
        """Update daily P&L tracking."""
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT INTO daily_pnl (date, realized_pnl, trades_count, wins, losses)
            VALUES (?, ?, 1, ?, ?)
            ON CONFLICT(date) DO UPDATE SET
                realized_pnl = realized_pnl + ?,
                trades_count = trades_count + 1,
                wins = wins + ?,
                losses = losses + ?
        """, (today, pnl, 1 if is_win else 0, 0 if is_win else 1,
              pnl, 1 if is_win else 0, 0 if is_win else 1))
        self.conn.commit()

    def get_daily_pnl(self, date: Optional[str] = None) -> dict:
        """Get P&L for a specific date or today."""
        if date is None:
            date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM daily_pnl WHERE date = ?", (date,))
        row = cursor.fetchone()
        if row:
            return dict(row)
        return {"date": date, "realized_pnl": 0, "trades_count": 0,
                "wins": 0, "losses": 0}

    def get_total_pnl(self) -> float:
        """Get total realized P&L."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT COALESCE(SUM(realized_pnl), 0) as total FROM daily_pnl")
        return cursor.fetchone()["total"]

    def log_event(self, event_type: str, details: str = None):
        """Log a system event."""
        now = datetime.now(timezone.utc).isoformat()
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT INTO events (timestamp, event_type, details)
            VALUES (?, ?, ?)
        """, (now, event_type, details))
        self.conn.commit()

    def get_recent_trades(self, limit: int = 20) -> list:
        """Get recent trades."""
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT * FROM trades ORDER BY timestamp DESC LIMIT ?", (limit,)
        )
        return [dict(row) for row in cursor.fetchall()]

    def get_trade_stats(self) -> dict:
        """Get overall trading statistics."""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT
                COUNT(*) as total_trades,
                COALESCE(SUM(cost_usd), 0) as total_volume,
                COALESCE(SUM(CASE WHEN pnl > 0 THEN 1 ELSE 0 END), 0) as wins,
                COALESCE(SUM(CASE WHEN pnl < 0 THEN 1 ELSE 0 END), 0) as losses
            FROM trades
        """)
        row = cursor.fetchone()
        total_pnl = self.get_total_pnl()
        return {
            "total_trades": row["total_trades"],
            "total_volume": row["total_volume"],
            "wins": row["wins"],
            "losses": row["losses"],
            "win_rate": (row["wins"] / row["total_trades"] * 100)
            if row["total_trades"] > 0 else 0,
            "total_pnl": total_pnl,
        }

    def close(self):
        self.conn.close()
