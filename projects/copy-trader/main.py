#!/usr/bin/env python3
"""
Copy Trader — Exchange Copy Trading System
Mirrors trades from a leader account to a follower account.

Usage:
    python main.py                    # Run with config.yaml
    python main.py --config my.yaml   # Custom config
    python main.py --dry-run          # Force dry run mode
    python main.py --status           # Show current status
"""

import argparse
import asyncio
import logging
import sys
import signal
import yaml
from pathlib import Path

from src.trader import CopyTrader


def setup_logging(level: str = "INFO", log_file: str = None):
    """Configure logging."""
    handlers = [logging.StreamHandler(sys.stdout)]
    if log_file:
        handlers.append(logging.FileHandler(log_file))

    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=handlers,
    )


def load_config(path: str) -> dict:
    """Load YAML configuration."""
    config_path = Path(path)
    if not config_path.exists():
        print(f"Error: Config file not found: {path}")
        print(f"Copy config.example.yaml to {path} and fill in your details.")
        sys.exit(1)

    with open(config_path) as f:
        return yaml.safe_load(f)


def main():
    parser = argparse.ArgumentParser(description="Copy Trader")
    parser.add_argument(
        "--config", "-c", default="config.yaml",
        help="Path to config file (default: config.yaml)"
    )
    parser.add_argument(
        "--dry-run", "-d", action="store_true",
        help="Force dry run mode (overrides config)"
    )
    parser.add_argument(
        "--status", "-s", action="store_true",
        help="Show current status and exit"
    )
    args = parser.parse_args()

    # Load config
    config = load_config(args.config)

    # Force dry run if flag set
    if args.dry_run:
        config["mode"] = "dry_run"

    # Setup logging
    log_cfg = config.get("logging", {})
    setup_logging(
        level=log_cfg.get("level", "INFO"),
        log_file=log_cfg.get("file"),
    )

    logger = logging.getLogger(__name__)

    # Create trader
    trader = CopyTrader(config)

    # Status mode
    if args.status:
        status = trader.get_status()
        print("\n📊 Copy Trader Status")
        print("=" * 40)
        print(f"  Mode:           {status['mode']}")
        print(f"  Running:        {status['running']}")
        print(f"  Kill Switch:    {status['killed']}")
        if status['killed']:
            print(f"  Kill Reason:    {status['kill_reason']}")
        print(f"  Open Positions: {status['open_positions']}")
        print(f"  Today P&L:      ${status['today_pnl']:,.2f}")
        print(f"  Today Trades:   {status['today_trades']}")
        print(f"  Total P&L:      ${status['total_pnl']:,.2f}")
        print(f"  Total Trades:   {status['total_trades']}")
        print(f"  Win Rate:       {status['win_rate']:.1f}%")
        print("=" * 40)
        return

    # Setup signal handlers
    loop = asyncio.new_event_loop()

    def shutdown(sig):
        logger.info(f"Received {sig.name}, shutting down...")
        loop.create_task(trader.stop())

    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, shutdown, sig)

    # Run
    print("""
╔══════════════════════════════════════════╗
║         COPY TRADER v1.0.0              ║
║   Exchange Copy Trading System          ║
╠══════════════════════════════════════════╣
║  Mode: {mode:<33}║
║  Press Ctrl+C to stop                   ║
╚══════════════════════════════════════════╝
    """.format(mode=config.get("mode", "dry_run").upper()))

    try:
        loop.run_until_complete(trader.start())
    except KeyboardInterrupt:
        logger.info("Shutting down...")
        loop.run_until_complete(trader.stop())
    finally:
        loop.close()


if __name__ == "__main__":
    main()
