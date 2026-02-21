#!/usr/bin/env python3
"""
Polymarket Fred Bot — Dashboard

Flask web app. Reads state.json written by bot.py and serves a live dashboard.
Runs on port 8080. Protect with nginx + basic auth in production.

Usage:
  python dashboard/app.py
  # Then visit http://your-droplet-ip:8080
"""

import os, json
from datetime import datetime, timezone
from flask import Flask, render_template, jsonify

app = Flask(__name__)

STATE_FILE     = os.getenv("STATE_FILE",     "/opt/polymarket-fred-bot/state.json")
POSITIONS_FILE = os.getenv("POSITIONS_FILE", "/opt/polymarket-fred-bot/positions.json")
TRADE_LOG_FILE = os.getenv("TRADE_LOG_FILE", "/opt/polymarket-fred-bot/trade_log.json")

def load_json(path: str, default):
    try:
        with open(path) as f:
            return json.load(f)
    except:
        return default

@app.route("/")
def index():
    return render_template("dashboard.html")

@app.route("/api/state")
def api_state():
    state     = load_json(STATE_FILE, {})
    positions = load_json(POSITIONS_FILE, {"open": {}, "closed": [], "stats": {}})
    trade_log = load_json(TRADE_LOG_FILE, [])

    # Calculate PnL
    stats = positions.get("stats", {})
    total_in  = stats.get("total_invested", 0)
    total_out = stats.get("total_returned", 0)
    open_cost = sum(p["cost_usdc"] for p in positions["open"].values())
    open_potential = sum(p["potential_profit"] for p in positions["open"].values())

    return jsonify({
        "scan_time":         state.get("scan_time"),
        "markets_scanned":   state.get("markets_scanned", 0),
        "opportunity_count": len(state.get("opportunities", [])),
        "opportunities":     state.get("opportunities", [])[:20],
        "bot_status":        state.get("bot_status", {}),
        "positions": {
            "open":          list(positions["open"].values()),
            "closed":        positions["closed"][-20:],
            "stats": {
                **stats,
                "pnl":            round(total_out - total_in, 2),
                "open_count":     len(positions["open"]),
                "open_cost":      round(open_cost, 2),
                "open_potential": round(open_potential, 2),
            }
        },
        "trade_log":         trade_log[-30:],
        "server_time":       datetime.now(timezone.utc).isoformat(),
    })

@app.route("/api/opportunities")
def api_opportunities():
    state = load_json(STATE_FILE, {})
    return jsonify(state.get("opportunities", []))

@app.route("/api/positions")
def api_positions():
    return jsonify(load_json(POSITIONS_FILE, {}))

@app.route("/api/trade_log")
def api_trade_log():
    return jsonify(load_json(TRADE_LOG_FILE, []))

@app.route("/health")
def health():
    return jsonify({"status": "ok", "time": datetime.now(timezone.utc).isoformat()})

if __name__ == "__main__":
    port = int(os.getenv("DASHBOARD_PORT", "8080"))
    app.run(host="0.0.0.0", port=port, debug=False)
