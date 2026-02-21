#!/usr/bin/env python3
"""
Polymarket Bond Scanner Engine

Core scanning logic. Fetches all active markets, scores them,
and writes results to shared state file for dashboard + Fred.
"""

import os, sys, json, time, logging, requests
from datetime import datetime, timezone
from dataclasses import dataclass, asdict
from typing import Optional

log = logging.getLogger("scanner")

GAMMA_API = "https://gamma-api.polymarket.com"
CLOB_API  = "https://clob.polymarket.com"

# ── Config (overridable via env) ──────────────────────────────────────────────

MIN_PROB    = float(os.getenv("MIN_PROB",    "0.93"))
MAX_DAYS    = int(os.getenv("MAX_DAYS",      "60"))
MIN_VOLUME  = float(os.getenv("MIN_VOLUME",  "500"))
MAX_POS     = float(os.getenv("MAX_POS",     "200"))
MAX_TRADES  = int(os.getenv("MAX_TRADES",    "10"))
STATE_FILE  = os.getenv("STATE_FILE",        "/opt/polymarket-fred-bot/state.json")

# ── Data ──────────────────────────────────────────────────────────────────────

@dataclass
class Opportunity:
    market_id:     str
    question:      str
    token_id:      str
    side:          str        # YES or NO
    price:         float      # Current market price
    end_date:      str        # ISO string
    days_left:     float
    volume_24h:    float
    return_pct:    float      # Gross return at resolution
    annualized:    float      # Annualized return
    slug:          str
    condition_id:  str
    url:           str
    score:         float      # Composite score for ranking
    flagged_at:    str = ""   # When this was first seen

    def to_dict(self):
        return asdict(self)

# ── Fetching ──────────────────────────────────────────────────────────────────

def fetch_all_markets() -> list:
    all_markets, offset, limit = [], 0, 100
    while True:
        try:
            r = requests.get(f"{GAMMA_API}/markets",
                params={"active":"true","closed":"false","limit":limit,"offset":offset},
                timeout=15)
            r.raise_for_status()
            batch = r.json()
        except Exception as e:
            log.error(f"Market fetch error (offset={offset}): {e}")
            break
        if not batch:
            break
        all_markets.extend(batch)
        if len(batch) < limit:
            break
        offset += limit
        time.sleep(0.25)
    return all_markets

def get_clob_price(token_id: str) -> Optional[float]:
    try:
        r = requests.get(f"{CLOB_API}/price",
            params={"token_id": token_id, "side": "BUY"}, timeout=8)
        r.raise_for_status()
        return float(r.json().get("price", 0))
    except:
        return None

# ── Analysis ──────────────────────────────────────────────────────────────────

def parse_date(market: dict) -> Optional[datetime]:
    for f in ["endDate","end_date","endDateIso","resolutionDate"]:
        raw = market.get(f)
        if not raw:
            continue
        try:
            dt = datetime.fromisoformat(str(raw).replace("Z","+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except:
            continue
    return None

def parse_prices(market: dict) -> tuple[Optional[float], Optional[float]]:
    try:
        raw = market.get("outcomePrices","[]")
        prices = json.loads(raw) if isinstance(raw, str) else raw
        yes = float(prices[0]) if len(prices) > 0 else None
        no  = float(prices[1]) if len(prices) > 1 else None
        return yes, no
    except:
        return None, None

def parse_tokens(market: dict) -> tuple[Optional[str], Optional[str]]:
    try:
        raw = market.get("clobTokenIds","[]")
        tokens = json.loads(raw) if isinstance(raw, str) else raw
        return (tokens[0] if len(tokens) > 0 else None,
                tokens[1] if len(tokens) > 1 else None)
    except:
        return None, None

def score_opportunity(price: float, days: float, volume: float, annualized: float) -> float:
    """
    Composite score (higher = better).
    Weights: annualized return 40%, probability 30%, volume 20%, days (shorter = better) 10%
    """
    prob_score    = (price - MIN_PROB) / (1.0 - MIN_PROB) * 100  # 0-100
    volume_score  = min(volume / 10000, 1.0) * 100                # 0-100, caps at $10k
    days_score    = max(0, (MAX_DAYS - days) / MAX_DAYS) * 100    # shorter = higher
    ann_score     = min(annualized / 200, 1.0) * 100              # 0-100, caps at 200%
    return round(0.4*ann_score + 0.3*prob_score + 0.2*volume_score + 0.1*days_score, 2)

def analyze(market: dict) -> Optional[Opportunity]:
    # Binary markets only
    try:
        outcomes = json.loads(market.get("outcomes","[]")) if isinstance(market.get("outcomes"), str) else market.get("outcomes",[])
        if len(outcomes) != 2:
            return None
    except:
        return None

    volume = float(market.get("volume24hr", 0) or 0)
    if volume < MIN_VOLUME:
        return None

    end_date = parse_date(market)
    if not end_date:
        return None

    now = datetime.now(timezone.utc)
    if end_date <= now:
        return None

    days = (end_date - now).total_seconds() / 86400
    if days > MAX_DAYS:
        return None

    yes_price, no_price = parse_prices(market)
    if yes_price is None or no_price is None:
        return None

    # Determine qualifying side
    if yes_price >= MIN_PROB:
        side, price, idx = "YES", yes_price, 0
    elif no_price >= MIN_PROB:
        side, price, idx = "NO", no_price, 1
    else:
        return None

    yes_tid, no_tid = parse_tokens(market)
    token_id = yes_tid if side == "YES" else no_tid
    if not token_id:
        return None

    ret_pct    = (1.0 - price) / price * 100
    annualized = ret_pct * (365 / max(days, 1))
    slug       = market.get("slug", "")

    return Opportunity(
        market_id    = str(market.get("id","")),
        question     = market.get("question", market.get("title","Unknown")),
        token_id     = token_id,
        side         = side,
        price        = round(price, 4),
        end_date     = end_date.isoformat(),
        days_left    = round(days, 1),
        volume_24h   = round(volume, 2),
        return_pct   = round(ret_pct, 3),
        annualized   = round(annualized, 1),
        slug         = slug,
        condition_id = market.get("conditionId",""),
        url          = f"https://polymarket.com/event/{slug}" if slug else "",
        score        = score_opportunity(price, days, volume, annualized),
        flagged_at   = datetime.now(timezone.utc).isoformat(),
    )

# ── Position Sizing ───────────────────────────────────────────────────────────

def position_size(opp: Opportunity, bankroll: float) -> float:
    p = opp.price
    b = (1.0 / p) - 1.0
    kelly = p - (1.0 - p) / b
    raw   = bankroll * kelly * 0.25  # quarter-Kelly
    cap   = bankroll / MAX_TRADES
    size  = min(raw, MAX_POS, cap)
    return round(max(size, 10.0), 2)

# ── Main Scan ─────────────────────────────────────────────────────────────────

def run_scan(bankroll: float = 1000.0) -> dict:
    log.info("Starting market scan…")
    start = time.time()
    markets = fetch_all_markets()
    opps = []

    for m in markets:
        try:
            opp = analyze(m)
            if opp:
                opps.append(opp)
        except Exception as e:
            log.debug(f"Analysis error: {e}")

    opps.sort(key=lambda x: x.score, reverse=True)

    result = {
        "scan_time":        datetime.now(timezone.utc).isoformat(),
        "duration_seconds": round(time.time() - start, 2),
        "markets_scanned":  len(markets),
        "opportunities":    [o.to_dict() for o in opps],
        "top_3_summary":    [],
        "config": {
            "min_prob":   MIN_PROB,
            "max_days":   MAX_DAYS,
            "min_volume": MIN_VOLUME,
            "bankroll":   bankroll,
        }
    }

    # Build summary for Fred's Telegram message
    for opp in opps[:3]:
        size = position_size(opp, bankroll)
        profit = round(size * opp.return_pct / 100, 2)
        result["top_3_summary"].append({
            "question":    opp.question[:80],
            "side":        opp.side,
            "price":       opp.price,
            "return_pct":  opp.return_pct,
            "annualized":  opp.annualized,
            "days_left":   opp.days_left,
            "suggested_size": size,
            "potential_profit": profit,
            "url":         opp.url,
        })

    log.info(f"Scan complete: {len(markets)} markets, {len(opps)} opportunities found")
    return result

if __name__ == "__main__":
    import argparse
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("--bankroll", type=float, default=1000.0)
    args = parser.parse_args()
    result = run_scan(args.bankroll)
    print(json.dumps(result, indent=2))
