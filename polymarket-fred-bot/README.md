# 🤖 Polymarket Fred Bot

**Autonomous bond scanner and trader for Polymarket prediction markets.**
Built to run on DigitalOcean and be deployed by Fred (OpenClaw AI agent).

---

## What It Does

Scans every active Polymarket market every 6 hours.
Finds "bond opportunities" — markets trading at ≥93% YES or NO with a short time to resolution.
Sizes positions using quarter-Kelly, executes trades automatically, and reports everything to Telegram.
Runs a live web dashboard so you can see exactly what the bot is doing at any time.

---

## Strategy: Why This Works

On Polymarket, when a market trades at 94¢ YES and resolves in 20 days, you earn ~6% in 20 days (~110% annualized) if the outcome is correct. These "near-certain" markets behave like short-duration bonds. The risk is low but nonzero (black swans exist). The key is diversification across many small positions, never concentrating too much capital in one event.

**No fees** apply to standard Polymarket markets. Fees only apply to 15-min/5-min crypto markets, which this bot avoids.

---

## Project Structure

```
polymarket-fred-bot/
├── bot.py                     # Main runner — orchestrates everything
├── scanner/
│   ├── scanner.py             # Market fetching + opportunity analysis
│   └── executor.py            # Order placement + position ledger
├── dashboard/
│   ├── app.py                 # Flask web server (port 8080)
│   └── templates/
│       └── dashboard.html     # Live dashboard UI
├── systemd/
│   └── services.conf          # systemd service definitions
├── .env.example               # Environment variable template
├── requirements.txt
└── README.md
```

**Runtime data files (auto-created at `/opt/polymarket-fred-bot/`):**

```
state.json          # Latest scan results (dashboard reads this)
positions.json      # Open + closed position ledger
trade_log.json      # Full trade history
bot.log             # Application log
```

---

## Setup Guide

### Step 1 — Clone and install

```bash
git clone https://github.com/YOUR_USERNAME/polymarket-fred-bot.git
cd polymarket-fred-bot
pip install -r requirements.txt --break-system-packages
mkdir -p /opt/polymarket-fred-bot
```

### Step 2 — Configure environment

```bash
cp .env.example .env
nano .env
# Fill in your Telegram bot token and chat ID
# Leave wallet keys blank for now (scan-only mode works without them)
```

### Step 3 — Test scan (no wallet needed)

```bash
export $(grep -v '^#' .env | xargs)
python bot.py --bankroll 1000
```

You'll see output like:

```
2026-02-22 10:00:00  INFO     Starting market scan...
2026-02-22 10:00:03  INFO     Total active markets fetched: 847
2026-02-22 10:00:05  INFO     Scan complete: 847 markets, 12 opportunities found
```

And your Telegram will receive a message with the top 3 opportunities.

### Step 4 — Launch the dashboard

```bash
python dashboard/app.py &
# Visit http://your-droplet-ip:8080
```

### Step 5 — Set up your Polymarket wallet

You need two things:

1. Your wallet's **private key** (from MetaMask or email wallet settings)
2. Your **Polymarket proxy address** (visible in your Polymarket account)

Add them to your `.env`:

```
POLYMARKET_PRIVATE_KEY=0xabc...
POLYMARKET_PROXY_ADDRESS=0xdef...
```

### Step 6 — Dry-run with execution (simulates trades)

```bash
python bot.py --execute --bankroll 1000
```

Trades will appear in the dashboard and Telegram as `[DRY RUN]` — nothing is sent to Polymarket.

### Step 7 — Go live

```bash
python bot.py --execute --live --bankroll 1000
```

⚠️ This sends real orders. Start small.

### Step 8 — Install as system services (auto-restart on reboot)

```bash
# Copy the service definitions from systemd/services.conf
# into two separate files:

cat > /etc/systemd/system/polymarket-bot.service << 'EOF'
[Unit]
Description=Polymarket Fred Bond Bot
After=network.target
[Service]
Type=simple
User=root
WorkingDirectory=/opt/polymarket-fred-bot
EnvironmentFile=/opt/polymarket-fred-bot/.env
ExecStart=/usr/bin/python3 /opt/polymarket-fred-bot/bot.py --continuous --execute --bankroll 1000 --interval 21600
Restart=always
RestartSec=30
[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/polymarket-dashboard.service << 'EOF'
[Unit]
Description=Polymarket Fred Dashboard
After=network.target
[Service]
Type=simple
User=root
WorkingDirectory=/opt/polymarket-fred-bot
EnvironmentFile=/opt/polymarket-fred-bot/.env
ExecStart=/usr/bin/python3 /opt/polymarket-fred-bot/dashboard/app.py
Restart=always
RestartSec=10
[Install]
WantedBy=multi-user.target
EOF

# Enable and start
systemctl daemon-reload
systemctl enable polymarket-bot polymarket-dashboard
systemctl start polymarket-bot polymarket-dashboard

# Check status
systemctl status polymarket-bot
systemctl status polymarket-dashboard

# Watch logs live
journalctl -u polymarket-bot -f
```

---

## CLI Reference

| Flag           | Default | Description                             |
|----------------|---------|-----------------------------------------|
| `--bankroll`   | 1000    | Total capital in USDC                   |
| `--continuous` | off     | Loop forever                            |
| `--execute`    | off     | Enable trade execution                  |
| `--live`       | off     | Send real orders (requires `--execute`) |
| `--interval`   | 21600   | Seconds between scans (21600 = 6 hours) |
| `--max-execs`  | 3       | Max new trades per scan cycle           |
| `--debug`      | off     | Verbose logging                         |

---

## Dashboard

Visit `http://your-droplet-ip:8080` after starting the dashboard service.

**What you can see:**

- Live count of markets scanned and opportunities found
- All current bond opportunities ranked by annualized return
- Open positions with cost, potential profit, days remaining
- Trade log (every execution attempt, success or failure)
- Closed positions with win/loss and actual PnL
- All-time stats: total invested, returned, PnL, win rate

Dashboard auto-refreshes every 60 seconds.

---

## Risk Management

- **Quarter-Kelly sizing** — Conservative, never overbet
- **$200 max per trade** — Hard cap on single position
- **10 max open trades** — Capital spread across many positions
- **$500 min volume filter** — Avoids illiquid ghost markets
- **Duplicate prevention** — Won't enter the same market twice
- **No fees on standard markets** — 100% of return is yours

---

## Briefing Fred

Send this to Fred on Telegram to have him deploy and run the bot:

> "Fred, I want you to deploy the Polymarket bond bot from GitHub.
> Clone the repo at [REPO URL] to /opt/polymarket-fred-bot.
> Install requirements with pip install -r requirements.txt --break-system-packages.
> Copy .env.example to .env and load the environment.
> Run python bot.py --bankroll 1000 for a single test scan.
> Show me the output, then set up both systemd services so it runs continuously.
> Also start the dashboard on port 8080 and tell me the URL to visit."

---

## What Fred Can Be Asked to Extend

Once deployed, you can ask Fred to add features:

- *"Fred, add a keyword blacklist — skip any market mentioning 'Trump' or 'impeach'"*
- *"Fred, send me a daily PnL summary at 8am"*
- *"Fred, if any open position drops below 80% probability, alert me immediately"*
- *"Fred, track which categories of markets perform best and weight them higher"*
- *"Fred, build Phase 2 — the AI probability mismatch scanner"*

---

## Warnings

1. **Black swan risk** — 95% markets can go to 0 on unexpected news
2. **Resolution disputes** — Polymarket uses UMA oracle; occasionally unexpected resolutions occur
3. **Correlated positions** — 5 Fed rate cut markets all lose together; diversify across topics
4. **Start small** — Test with $100-200 before committing larger capital
5. **This is not financial advice** — Past performance does not guarantee future results

---

## License

MIT — do whatever you want with this.
