#!/usr/bin/env python3
"""
Polymarket Fred Bot — Main Runner

Orchestrates: scan → analyze → execute → notify → repeat.
Run this as your main process on DigitalOcean.

Usage:
  python bot.py                          # Dry-run, single scan
  python bot.py --continuous             # Loop every 6 hours, dry-run
  python bot.py --continuous --live      # Loop + real trades
  python bot.py --bankroll 500           # Set capital
  python bot.py --interval 21600         # Custom scan interval (seconds)
"""

import os, sys, json, time, logging, argparse, requests
from datetime import datetime, timezone

# Make sure scanner/ is importable
sys.path.insert(0, os.path.dirname(__file__))
from scanner.scanner  import run_scan, position_size
from scanner.executor import execute_trade, count_open_positions, load_positions, load_trade_log

# ── Logging ───────────────────────────────────────────────────────────────────

logging.basicConfig(
    level    = logging.INFO,
    format   = "%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt  = "%Y-%m-%d %H:%M:%S",
    handlers = [
        logging.StreamHandler(),
        logging.FileHandler("/opt/polymarket-fred-bot/bot.log", mode="a"),
    ]
)
log = logging.getLogger("bot")

STATE_FILE   = os.getenv("STATE_FILE",   "/opt/polymarket-fred-bot/state.json")
TELEGRAM_BOT = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CID = os.getenv("TELEGRAM_CHAT_ID",   "")

MAX_TRADES   = int(os.getenv("MAX_TRADES", "10"))
MAX_EXECS    = int(os.getenv("MAX_EXECS_PER_SCAN", "3"))

# ── State ─────────────────────────────────────────────────────────────────────

def save_state(data: dict):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, "w") as f:
        json.dump(data, f, indent=2)

# ── Telegram ──────────────────────────────────────────────────────────────────

def send_telegram(message: str):
    if not TELEGRAM_BOT or not TELEGRAM_CID:
        log.debug("Telegram not configured, skipping notification")
        return
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT}/sendMessage"
        r = requests.post(url, json={
            "chat_id":    TELEGRAM_CID,
            "text":       message,
            "parse_mode": "Markdown",
        }, timeout=10)
        r.raise_for_status()
        log.info("Telegram notification sent")
    except Exception as e:
        log.error(f"Telegram error: {e}")

def build_telegram_message(scan_result: dict, executed: list, dry_run: bool) -> str:
    mode = "🔵 DRY RUN" if dry_run else "🟢 LIVE"
    now  = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    opps = scan_result.get("opportunities", [])
    top3 = scan_result.get("top_3_summary", [])
    positions = load_positions()
    stats = positions.get("stats", {})

    lines = [
        f"*🤖 Polymarket Bond Scanner*",
        f"_{now}_ | {mode}",
        f"",
        f"📊 *Scan Results*",
        f"  Markets scanned: {scan_result['markets_scanned']}",
        f"  Opportunities found: {len(opps)}",
        f"  Open positions: {count_open_positions()}/{MAX_TRADES}",
        f"",
    ]

    if top3:
        lines.append("🏆 *Top Opportunities*")
        for i, t in enumerate(top3, 1):
            lines += [
                f"  *{i}. {t['question'][:55]}*",
                f"     BUY {t['side']} @ ${t['price']:.3f} | {t['return_pct']:.2f}% return ({t['annualized']:.0f}%/yr)",
                f"     Resolves in {t['days_left']} days | Suggested: ${t['suggested_size']}",
                f"     [View on Polymarket]({t['url']})" if t.get("url") else "",
                f"",
            ]

    if executed:
        lines.append("✅ *Trades Executed This Scan*")
        for ex in executed:
            status = "✅" if ex["success"] else "❌"
            lines.append(f"  {status} {ex['side']} ${ex['size_usdc']:.2f} — {ex['question'][:50]}")
        lines.append("")

    if stats.get("win") or stats.get("loss"):
        total_in  = stats.get("total_invested", 0)
        total_out = stats.get("total_returned", 0)
        pnl       = round(total_out - total_in, 2)
        lines += [
            f"💰 *All-Time Stats*",
            f"  W/L: {stats.get('win',0)}/{stats.get('loss',0)} | PnL: ${pnl:+.2f}",
            f"",
        ]

    return "\n".join(l for l in lines if l is not None)

# ── Core Cycle ────────────────────────────────────────────────────────────────

def run_cycle(bankroll: float, live: bool, auto_execute: bool, max_execs: int) -> dict:
    log.info(f"=== Starting scan cycle (live={live}, auto_execute={auto_execute}) ===")

    # 1. Scan
    scan_result = run_scan(bankroll=bankroll)

    # 2. Save state for dashboard
    state = {
        **scan_result,
        "positions":  load_positions(),
        "trade_log":  load_trade_log()[-50:],  # last 50 trades for dashboard
        "bot_status": {
            "live":         live,
            "auto_execute": auto_execute,
            "bankroll":     bankroll,
            "last_scan":    datetime.now(timezone.utc).isoformat(),
        }
    }
    save_state(state)

    # 3. Execute if enabled
    executed = []
    if auto_execute:
        open_count = count_open_positions()
        slots = MAX_TRADES - open_count
        to_trade = scan_result["opportunities"][:min(max_execs, slots)]

        for opp in to_trade:
            size = _calc_size(opp, bankroll)
            result = execute_trade(opp, size, dry_run=not live)
            executed.append(result)
            time.sleep(1)

    # 4. Notify
    msg = build_telegram_message(scan_result, executed, dry_run=not live)
    send_telegram(msg)
    log.info(f"Cycle complete. {len(scan_result['opportunities'])} opps, {len(executed)} executed")

    return scan_result

def _calc_size(opp: dict, bankroll: float) -> float:
    p = opp["price"]
    b = (1.0 / p) - 1.0
    kelly = p - (1.0 - p) / b
    raw   = bankroll * kelly * 0.25
    cap   = bankroll / MAX_TRADES
    return round(max(min(raw, 200.0, cap), 10.0), 2)

# ── Entry Point ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Polymarket Fred Bot")
    parser.add_argument("--bankroll",    type=float, default=1000.0)
    parser.add_argument("--continuous",  action="store_true")
    parser.add_argument("--live",        action="store_true", help="Send real orders")
    parser.add_argument("--execute",     action="store_true", help="Auto-execute trades")
    parser.add_argument("--interval",    type=int,   default=21600, help="Scan interval secs (default 6h)")
    parser.add_argument("--max-execs",   type=int,   default=MAX_EXECS)
    parser.add_argument("--debug",       action="store_true")
    args = parser.parse_args()

    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)

    if args.live and not args.execute:
        log.warning("--live has no effect without --execute")

    if args.live:
        log.warning("⚠️  LIVE MODE ENABLED — real orders will be placed")
        confirm = input("Type 'yes' to confirm: ")
        if confirm.strip().lower() != "yes":
            log.info("Aborted.")
            sys.exit(0)

    send_telegram(f"🤖 *Polymarket Bond Bot started*\nMode: {'LIVE' if args.live else 'DRY RUN'} | Bankroll: ${args.bankroll}")

    if args.continuous:
        scan_num = 0
        while True:
            scan_num += 1
            log.info(f"─── Scan #{scan_num} ───")
            try:
                run_cycle(args.bankroll, args.live, args.execute, args.max_execs)
            except KeyboardInterrupt:
                log.info("Bot stopped.")
                send_telegram("🛑 Polymarket Bond Bot stopped.")
                break
            except Exception as e:
                log.error(f"Cycle error: {e}")
                send_telegram(f"⚠️ Bot error: {e}")
            log.info(f"Next scan in {args.interval}s ({args.interval//3600}h)")
            time.sleep(args.interval)
    else:
        run_cycle(args.bankroll, args.live, args.execute, args.max_execs)

if __name__ == "__main__":
    main()
