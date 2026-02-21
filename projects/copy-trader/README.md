# Copy Trader

**Exchange copy trading system** — mirrors trades from a leader account to a follower account in real-time.

## Features

- **Multi-exchange support** via ccxt: Binance, Bybit, OKX, MEXC, Gate.io, KuCoin, Bitget
- **Real-time position monitoring** — detects opens, closes, increases, and partial closes
- **Configurable position scaling** — percentage or fixed multiplier
- **Risk management:**
  - Kill switch (manual or automatic)
  - Max drawdown protection
  - Max daily loss limit
  - Per-position and total exposure limits
  - Pair whitelist/blacklist
  - Optional stop-loss and take-profit overrides
- **Telegram notifications** — trade alerts, errors, kill switch, daily summaries
- **Trade logging** — SQLite database with full history, P&L tracking, win rate
- **Dry run mode** — paper trading for testing without real money

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure
cp config.example.yaml config.yaml
# Edit config.yaml with your API keys and settings

# 3. Test with dry run
python main.py --dry-run

# 4. View the dashboard (in another terminal)
python dashboard.py
# Then open http://localhost:5000 in your browser

# 5. Go live (when ready)
python main.py
```

## Dashboard

The **web dashboard** shows real-time monitoring:
- Open positions + entry prices
- Live P&L (daily & total)
- Trade history with timestamps
- Win rate & performance stats
- Daily P&L chart
- Auto-refreshes every 5 seconds

**To run:**
```bash
python dashboard.py
```
Then visit **http://localhost:5000** in your browser.

## Configuration

See `config.example.yaml` for all options. Key settings:

| Setting | Description |
|---------|-------------|
| `mode` | `dry_run` or `live` |
| `leader.exchange` | Leader's exchange (binance, bybit, etc.) |
| `follower.exchange` | Follower's exchange |
| `copy_settings.scale_value` | Position size multiplier (1.0 = same size) |
| `copy_settings.max_position_usd` | Max single position in USD |
| `risk_management.max_drawdown_pct` | Kill switch trigger (% drawdown) |
| `risk_management.max_daily_loss_usd` | Kill switch trigger (daily $ loss) |

## How It Works

1. **Monitor** polls the leader's exchange every N seconds for position changes
2. **Detect** compares current positions to last snapshot
3. **Risk check** validates the trade against all limits
4. **Execute** places the mirrored order on the follower exchange
5. **Log** records the trade in SQLite with P&L calculation
6. **Notify** sends Telegram alert

## Commands

```bash
python main.py                    # Run with config.yaml
python main.py --config my.yaml   # Custom config file
python main.py --dry-run          # Force dry run mode
python main.py --status           # Show current stats
```

## Project Structure

```
copy-trader/
├── main.py              # Entry point & CLI
├── config.example.yaml  # Sample configuration
├── requirements.txt     # Python dependencies
├── README.md            # This file
└── src/
    ├── __init__.py
    ├── trader.py        # Core copy-trading engine
    ├── exchange.py      # Exchange API wrapper (ccxt)
    ├── monitor.py       # Leader position monitoring
    ├── risk.py          # Risk management & kill switch
    ├── notifier.py      # Telegram notifications
    └── db.py            # SQLite trade logging & P&L
```

## Safety

- **Always start with dry run mode** to verify behavior
- **Start small** — use low `scale_value` and `max_position_usd` initially
- **Monitor actively** for the first 24-48 hours
- Kill switch auto-triggers on max drawdown or daily loss limit
- All trades logged to SQLite for audit

## License

MIT
