#!/usr/bin/env python3
"""
Copy Trader Dashboard — Web UI for monitoring and controlling the bot.
Runs on port 5000 by default.
"""

import asyncio
import json
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

app = FastAPI()

DB_PATH = "copy_trader.db"
STATUS = {
    "running": False,
    "mode": "dry_run",
    "process": None,
}


def get_db():
    """Get database connection."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@app.get("/api/status")
def get_status():
    """Get current bot status."""
    try:
        conn = get_db()
        cursor = conn.cursor()
        
        # Get position count
        cursor.execute("SELECT COUNT(*) as count FROM positions")
        positions_count = cursor.fetchone()["count"]
        
        # Get today's P&L
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        cursor.execute(
            "SELECT * FROM daily_pnl WHERE date = ?", (today,)
        )
        daily = cursor.fetchone()
        
        # Get total stats
        cursor.execute(
            "SELECT COUNT(*) as total, COALESCE(SUM(pnl), 0) as total_pnl FROM trades"
        )
        stats = cursor.fetchone()
        
        conn.close()
        
        return {
            "running": STATUS["running"],
            "mode": STATUS["mode"],
            "open_positions": positions_count,
            "today_pnl": daily["realized_pnl"] if daily else 0,
            "today_trades": daily["trades_count"] if daily else 0,
            "total_trades": stats["total"],
            "total_pnl": stats["total_pnl"],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    except Exception as e:
        return {"error": str(e)}


@app.get("/api/positions")
def get_positions():
    """Get all open positions."""
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM positions ORDER BY opened_at DESC"
        )
        positions = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return positions
    except Exception as e:
        return {"error": str(e)}


@app.get("/api/trades")
def get_trades(limit: int = 50):
    """Get recent trades."""
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM trades ORDER BY timestamp DESC LIMIT ?", (limit,)
        )
        trades = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return trades
    except Exception as e:
        return {"error": str(e)}


@app.get("/api/stats")
def get_stats():
    """Get trading statistics."""
    try:
        conn = get_db()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT
                COUNT(*) as total_trades,
                COALESCE(SUM(CASE WHEN pnl > 0 THEN 1 ELSE 0 END), 0) as wins,
                COALESCE(SUM(CASE WHEN pnl < 0 THEN 1 ELSE 0 END), 0) as losses,
                COALESCE(SUM(pnl), 0) as total_pnl
            FROM trades
        """)
        row = cursor.fetchone()
        
        total = row["total_trades"]
        win_rate = (row["wins"] / total * 100) if total > 0 else 0
        
        conn.close()
        
        return {
            "total_trades": total,
            "wins": row["wins"],
            "losses": row["losses"],
            "win_rate": win_rate,
            "total_pnl": row["total_pnl"],
        }
    except Exception as e:
        return {"error": str(e)}


@app.get("/api/daily-pnl")
def get_daily_pnl(days: int = 30):
    """Get daily P&L for the last N days."""
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM daily_pnl ORDER BY date DESC LIMIT ?", (days,)
        )
        data = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return list(reversed(data))
    except Exception as e:
        return {"error": str(e)}


@app.get("/")
def get_dashboard():
    """Serve the dashboard HTML."""
    return HTMLResponse(DASHBOARD_HTML)


DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Copy Trader Dashboard</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }

        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, Cantarell, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }

        .container {
            max-width: 1400px;
            margin: 0 auto;
        }

        .header {
            background: white;
            border-radius: 12px;
            padding: 30px;
            margin-bottom: 30px;
            box-shadow: 0 10px 30px rgba(0, 0, 0, 0.2);
            display: flex;
            justify-content: space-between;
            align-items: center;
        }

        .header h1 {
            font-size: 32px;
            color: #333;
        }

        .header-status {
            display: flex;
            gap: 20px;
            align-items: center;
        }

        .status-badge {
            padding: 10px 20px;
            border-radius: 20px;
            font-weight: 600;
            font-size: 14px;
        }

        .status-running {
            background: #10b981;
            color: white;
        }

        .status-stopped {
            background: #ef4444;
            color: white;
        }

        .grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 20px;
            margin-bottom: 30px;
        }

        .card {
            background: white;
            border-radius: 12px;
            padding: 25px;
            box-shadow: 0 10px 30px rgba(0, 0, 0, 0.1);
        }

        .card-title {
            font-size: 14px;
            color: #666;
            text-transform: uppercase;
            font-weight: 600;
            margin-bottom: 10px;
            letter-spacing: 0.5px;
        }

        .card-value {
            font-size: 32px;
            font-weight: 700;
            color: #333;
        }

        .card-value.positive {
            color: #10b981;
        }

        .card-value.negative {
            color: #ef4444;
        }

        .card-subtitle {
            font-size: 12px;
            color: #999;
            margin-top: 8px;
        }

        .chart-container {
            background: white;
            border-radius: 12px;
            padding: 25px;
            margin-bottom: 30px;
            box-shadow: 0 10px 30px rgba(0, 0, 0, 0.1);
            position: relative;
            height: 400px;
        }

        .section {
            background: white;
            border-radius: 12px;
            padding: 25px;
            margin-bottom: 30px;
            box-shadow: 0 10px 30px rgba(0, 0, 0, 0.1);
        }

        .section-title {
            font-size: 18px;
            font-weight: 700;
            color: #333;
            margin-bottom: 20px;
            border-bottom: 2px solid #f0f0f0;
            padding-bottom: 15px;
        }

        table {
            width: 100%;
            border-collapse: collapse;
        }

        th {
            background: #f9fafb;
            padding: 12px;
            text-align: left;
            font-weight: 600;
            color: #666;
            font-size: 13px;
            text-transform: uppercase;
            border-bottom: 1px solid #e5e7eb;
        }

        td {
            padding: 15px 12px;
            border-bottom: 1px solid #f0f0f0;
            font-size: 14px;
            color: #333;
        }

        tr:hover {
            background: #f9fafb;
        }

        .badge {
            display: inline-block;
            padding: 6px 12px;
            border-radius: 20px;
            font-size: 12px;
            font-weight: 600;
        }

        .badge-buy {
            background: #dbeafe;
            color: #0c4a6e;
        }

        .badge-sell {
            background: #fecaca;
            color: #7c2d12;
        }

        .pnl-positive {
            color: #10b981;
            font-weight: 600;
        }

        .pnl-negative {
            color: #ef4444;
            font-weight: 600;
        }

        .loading {
            text-align: center;
            padding: 40px;
            color: #999;
        }

        .refresh-time {
            font-size: 12px;
            color: #999;
            text-align: right;
            margin-top: 15px;
        }

        @keyframes spin {
            to { transform: rotate(360deg); }
        }

        .spinner {
            display: inline-block;
            width: 20px;
            height: 20px;
            border: 3px solid #f0f0f0;
            border-top-color: #667eea;
            border-radius: 50%;
            animation: spin 0.8s linear infinite;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <div>
                <h1>📊 Copy Trader</h1>
                <p style="color: #666; margin-top: 8px;">Real-time exchange copy trading monitor</p>
            </div>
            <div class="header-status">
                <span class="status-badge status-running">● Live</span>
            </div>
        </div>

        <div class="grid" id="stats-grid">
            <div class="card">
                <div class="card-title">Open Positions</div>
                <div class="card-value" id="stat-positions">-</div>
            </div>
            <div class="card">
                <div class="card-title">Today P&L</div>
                <div class="card-value" id="stat-today-pnl">-</div>
                <div class="card-subtitle" id="stat-today-trades">-</div>
            </div>
            <div class="card">
                <div class="card-title">Total P&L</div>
                <div class="card-value" id="stat-total-pnl">-</div>
                <div class="card-subtitle" id="stat-total-trades">-</div>
            </div>
            <div class="card">
                <div class="card-title">Win Rate</div>
                <div class="card-value" id="stat-win-rate">-</div>
                <div class="card-subtitle" id="stat-record">-</div>
            </div>
        </div>

        <div class="chart-container">
            <canvas id="pnl-chart"></canvas>
        </div>

        <div class="section">
            <div class="section-title">Open Positions</div>
            <div id="positions-container" class="loading">
                <div class="spinner"></div> Loading...
            </div>
        </div>

        <div class="section">
            <div class="section-title">Recent Trades</div>
            <div id="trades-container" class="loading">
                <div class="spinner"></div> Loading...
            </div>
        </div>

        <div class="refresh-time" id="refresh-time">Last update: -</div>
    </div>

    <script>
        const API_BASE = '/api';
        let pnlChart = null;

        async function fetchData(endpoint) {
            try {
                const response = await fetch(`${API_BASE}${endpoint}`);
                if (!response.ok) throw new Error(`HTTP ${response.status}`);
                return await response.json();
            } catch (error) {
                console.error(`Error fetching ${endpoint}:`, error);
                return null;
            }
        }

        function formatCurrency(value) {
            return new Intl.NumberFormat('en-US', {
                style: 'currency',
                currency: 'USD',
                minimumFractionDigits: 2,
            }).format(value);
        }

        function formatPercent(value) {
            return (value).toFixed(1) + '%';
        }

        function updateStats(status, stats) {
            // Positions
            document.getElementById('stat-positions').textContent = status.open_positions;

            // Today P&L
            const todayPnl = document.getElementById('stat-today-pnl');
            todayPnl.textContent = formatCurrency(status.today_pnl);
            todayPnl.className = 'card-value ' + (status.today_pnl >= 0 ? 'positive' : 'negative');
            document.getElementById('stat-today-trades').textContent = `${status.today_trades} trades`;

            // Total P&L
            const totalPnl = document.getElementById('stat-total-pnl');
            totalPnl.textContent = formatCurrency(stats.total_pnl);
            totalPnl.className = 'card-value ' + (stats.total_pnl >= 0 ? 'positive' : 'negative');
            document.getElementById('stat-total-trades').textContent = `${stats.total_trades} trades`;

            // Win Rate
            document.getElementById('stat-win-rate').textContent = formatPercent(stats.win_rate);
            document.getElementById('stat-record').textContent = `${stats.wins}W ${stats.losses}L`;
        }

        async function updatePositions() {
            const positions = await fetchData('/positions');
            if (!positions) return;

            const container = document.getElementById('positions-container');
            if (positions.length === 0) {
                container.innerHTML = '<p style="color: #999; text-align: center; padding: 20px;">No open positions</p>';
                return;
            }

            let html = '<table><thead><tr><th>Symbol</th><th>Side</th><th>Amount</th><th>Entry Price</th><th>Cost</th><th>Opened</th></tr></thead><tbody>';
            positions.forEach(pos => {
                const date = new Date(pos.opened_at).toLocaleDateString();
                html += `<tr>
                    <td><strong>${pos.symbol}</strong></td>
                    <td><span class="badge ${pos.side === 'long' ? 'badge-buy' : 'badge-sell'}">${pos.side.toUpperCase()}</span></td>
                    <td>${parseFloat(pos.amount).toFixed(6)}</td>
                    <td>$${parseFloat(pos.entry_price).toFixed(2)}</td>
                    <td>${formatCurrency(pos.cost_usd)}</td>
                    <td>${date}</td>
                </tr>`;
            });
            html += '</tbody></table>';
            container.innerHTML = html;
        }

        async function updateTrades() {
            const trades = await fetchData('/trades?limit=20');
            if (!trades) return;

            const container = document.getElementById('trades-container');
            if (trades.length === 0) {
                container.innerHTML = '<p style="color: #999; text-align: center; padding: 20px;">No trades yet</p>';
                return;
            }

            let html = '<table><thead><tr><th>Time</th><th>Symbol</th><th>Side</th><th>Amount</th><th>Price</th><th>P&L</th><th>Status</th></tr></thead><tbody>';
            trades.forEach(trade => {
                const time = new Date(trade.timestamp).toLocaleTimeString();
                const pnl = trade.pnl || 0;
                html += `<tr>
                    <td>${time}</td>
                    <td><strong>${trade.symbol}</strong></td>
                    <td><span class="badge ${trade.side === 'buy' ? 'badge-buy' : 'badge-sell'}">${trade.side.toUpperCase()}</span></td>
                    <td>${parseFloat(trade.amount).toFixed(6)}</td>
                    <td>$${parseFloat(trade.price || 0).toFixed(2)}</td>
                    <td><span class="${pnl >= 0 ? 'pnl-positive' : 'pnl-negative'}">${pnl >= 0 ? '+' : ''}${formatCurrency(pnl)}</span></td>
                    <td>${trade.status}</td>
                </tr>`;
            });
            html += '</tbody></table>';
            container.innerHTML = html;
        }

        async function updateChart() {
            const dailyData = await fetchData('/daily-pnl?days=30');
            if (!dailyData) return;

            const ctx = document.getElementById('pnl-chart').getContext('2d');

            if (pnlChart) pnlChart.destroy();

            pnlChart = new Chart(ctx, {
                type: 'line',
                data: {
                    labels: dailyData.map(d => new Date(d.date).toLocaleDateString('en-US', {month: 'short', day: 'numeric'})),
                    datasets: [{
                        label: 'Daily P&L',
                        data: dailyData.map(d => d.realized_pnl),
                        borderColor: '#667eea',
                        backgroundColor: 'rgba(102, 126, 234, 0.1)',
                        fill: true,
                        tension: 0.4,
                        borderWidth: 2,
                        pointRadius: 4,
                        pointBackgroundColor: '#667eea',
                        pointBorderColor: '#fff',
                        pointBorderWidth: 2,
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            display: true,
                            labels: {
                                usePointStyle: true,
                                font: {size: 12},
                            }
                        }
                    },
                    scales: {
                        y: {
                            beginAtZero: true,
                            ticks: {
                                callback: (value) => '$' + value.toFixed(0),
                            }
                        }
                    }
                }
            });
        }

        async function updateAll() {
            const status = await fetchData('/status');
            const stats = await fetchData('/stats');

            if (status && stats) {
                updateStats(status, stats);
            }

            await updatePositions();
            await updateTrades();
            await updateChart();

            document.getElementById('refresh-time').textContent = `Last update: ${new Date().toLocaleTimeString()}`;
        }

        // Initial load
        updateAll();

        // Refresh every 5 seconds
        setInterval(updateAll, 5000);
    </script>
</body>
</html>
"""


def main():
    print("""
╔════════════════════════════════════════════╗
║    Copy Trader Dashboard                   ║
║    Starting on http://localhost:5000       ║
╚════════════════════════════════════════════╝
    """)
    uvicorn.run(app, host="0.0.0.0", port=5000, log_level="info")


if __name__ == "__main__":
    main()
