#!/usr/bin/env python3
"""
Trade Executor

Handles actual order placement via py-clob-client.
Manages open positions in a local JSON ledger.
All actions are logged for dashboard display.
"""

import os, json, logging, time
from datetime import datetime, timezone
from typing import Optional

log = logging.getLogger("executor")

POSITIONS_FILE = os.getenv("POSITIONS_FILE", "/opt/polymarket-fred-bot/positions.json")
TRADE_LOG_FILE = os.getenv("TRADE_LOG_FILE", "/opt/polymarket-fred-bot/trade_log.json")
CLOB_API       = "https://clob.polymarket.com"

# ── Ledger Helpers ────────────────────────────────────────────────────────────

def load_positions() -> dict:
    try:
        with open(POSITIONS_FILE) as f:
            return json.load(f)
    except:
        return {"open": {}, "closed": [], "stats": {"total_invested": 0, "total_returned": 0, "win": 0, "loss": 0}}

def save_positions(data: dict):
    os.makedirs(os.path.dirname(POSITIONS_FILE), exist_ok=True)
    with open(POSITIONS_FILE, "w") as f:
        json.dump(data, f, indent=2)

def load_trade_log() -> list:
    try:
        with open(TRADE_LOG_FILE) as f:
            return json.load(f)
    except:
        return []

def append_trade_log(entry: dict):
    log_data = load_trade_log()
    log_data.append(entry)
    # Keep last 500 entries
    log_data = log_data[-500:]
    os.makedirs(os.path.dirname(TRADE_LOG_FILE), exist_ok=True)
    with open(TRADE_LOG_FILE, "w") as f:
        json.dump(log_data, f, indent=2)

# ── Duplicate Check ───────────────────────────────────────────────────────────

def already_in_position(token_id: str) -> bool:
    positions = load_positions()
    return token_id in positions.get("open", {})

def count_open_positions() -> int:
    return len(load_positions().get("open", {}))

# ── Core Execution ────────────────────────────────────────────────────────────

def execute_trade(opp: dict, size_usdc: float, dry_run: bool = True) -> dict:
    """
    Place a limit order on Polymarket.
    Returns result dict with success/failure details.
    """
    result = {
        "timestamp":   datetime.now(timezone.utc).isoformat(),
        "question":    opp["question"][:80],
        "token_id":    opp["token_id"],
        "side":        opp["side"],
        "price":       opp["price"],
        "size_usdc":   size_usdc,
        "shares":      round(size_usdc / opp["price"], 2),
        "dry_run":     dry_run,
        "success":     False,
        "order_id":    None,
        "error":       None,
    }

    # Guard: don't double-enter
    if already_in_position(opp["token_id"]):
        result["error"] = "Already have open position in this market"
        log.warning(f"Skipping duplicate position: {opp['question'][:50]}")
        append_trade_log(result)
        return result

    if dry_run:
        log.info(f"[DRY RUN] BUY {result['shares']} {opp['side']} shares @ {opp['price']}")
        log.info(f"          Cost: ${size_usdc:.2f} | Market: {opp['question'][:60]}")
        result["success"] = True
        result["order_id"] = "DRY_RUN"
        _record_open_position(opp, size_usdc, result["shares"], "DRY_RUN")
        append_trade_log(result)
        return result

    # Live execution
    try:
        from py_clob_client.client import ClobClient
        from py_clob_client.clob_types import OrderArgs, OrderType
        from py_clob_client.order_builder.constants import BUY

        pk    = os.environ.get("POLYMARKET_PRIVATE_KEY")
        proxy = os.environ.get("POLYMARKET_PROXY_ADDRESS")
        if not pk or not proxy:
            raise ValueError("Missing POLYMARKET_PRIVATE_KEY or POLYMARKET_PROXY_ADDRESS")

        client = ClobClient(CLOB_API, key=pk, chain_id=137, signature_type=1, funder=proxy)
        client.set_api_creds(client.create_or_derive_api_creds())

        order_args = OrderArgs(
            token_id = opp["token_id"],
            price    = round(opp["price"], 2),
            size     = result["shares"],
            side     = BUY,
        )
        signed = client.create_order(order_args)
        resp   = client.post_order(signed, OrderType.GTC)

        order_id = resp.get("orderID") or resp.get("id", "UNKNOWN")
        result["success"]  = True
        result["order_id"] = order_id
        log.info(f"✅ Order placed: {order_id} | {opp['question'][:50]}")
        _record_open_position(opp, size_usdc, result["shares"], order_id)

    except ImportError:
        result["error"] = "py-clob-client not installed"
        log.error("Run: pip install py-clob-client --break-system-packages")
    except Exception as e:
        result["error"] = str(e)
        log.error(f"Trade failed: {e}")

    append_trade_log(result)
    return result

def _record_open_position(opp: dict, cost_usdc: float, shares: float, order_id: str):
    positions = load_positions()
    positions["open"][opp["token_id"]] = {
        "question":    opp["question"],
        "side":        opp["side"],
        "price":       opp["price"],
        "cost_usdc":   cost_usdc,
        "shares":      shares,
        "end_date":    opp["end_date"],
        "days_left":   opp["days_left"],
        "return_pct":  opp["return_pct"],
        "order_id":    order_id,
        "url":         opp.get("url",""),
        "opened_at":   datetime.now(timezone.utc).isoformat(),
        "potential_profit": round(cost_usdc * opp["return_pct"] / 100, 2),
    }
    positions["stats"]["total_invested"] = round(
        positions["stats"]["total_invested"] + cost_usdc, 2)
    save_positions(positions)

def close_position(token_id: str, resolved_yes: bool):
    """Mark a position as resolved. Called manually or by resolution checker."""
    positions = load_positions()
    pos = positions["open"].pop(token_id, None)
    if not pos:
        log.warning(f"No open position found for token {token_id}")
        return

    won = (resolved_yes and pos["side"] == "YES") or (not resolved_yes and pos["side"] == "NO")
    payout = pos["shares"] if won else 0.0

    closed_entry = {**pos, "resolved_at": datetime.now(timezone.utc).isoformat(),
                    "won": won, "payout_usdc": round(payout, 2),
                    "pnl": round(payout - pos["cost_usdc"], 2)}
    positions["closed"].append(closed_entry)
    positions["stats"]["total_returned"] = round(
        positions["stats"]["total_returned"] + payout, 2)
    if won:
        positions["stats"]["win"] += 1
    else:
        positions["stats"]["loss"] += 1

    save_positions(positions)
    log.info(f"Position closed: {'WON' if won else 'LOST'} | {pos['question'][:50]}")

if __name__ == "__main__":
    # Quick test
    import logging
    logging.basicConfig(level=logging.INFO)
    print("Positions:", json.dumps(load_positions(), indent=2))
    print("Trade log entries:", len(load_trade_log()))
