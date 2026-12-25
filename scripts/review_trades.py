"""Reviews finished live trades from what the autotrader already saved.

Read-only. Run from the repository root:

    python3 -m scripts.review_trades                    totals per strategy, and trades that look wrong
    python3 -m scripts.review_trades --match PSNAFOR    everything that happened in one match
"""

import argparse
import ast
import json
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from scripts.paper_test_progress import KALSHI_MARKETS, REGION, aws_executable, query_partition

STRATEGIES = ("map_one_fade", "favorite_rebound", "map_break_quotes")
LOG_GROUP_PREFIX = "/aws/apprunner/hedge-trimmer-autotrader"
ORDER_LOG_MARKER = "POST /portfolio/events/orders: "
ACTIVITY_FIELDS = ("map_end_at", "signal_at", "result_received_at", "quote_requested_at", "submitted_at", "placed_at")
LOG_HOURS_AFTER = 1
PNL_TOLERANCE_DOLLARS = 0.005
KALSHI_ATTEMPTS = 6


# Reading the records

def live_records(strategy):
    return [r for r in query_partition(f"SIGNAL#{strategy}") if r.get("mode") == "live"]


def orders_of(record):
    """Filled or open orders. One-order strategies keep the order in the record itself."""
    if "orders" in record:
        return record["orders"]
    return [record] if record.get("client_order_id") else []


def filled_orders(record):
    return [order for order in orders_of(record) if order.get("filled_count")]


def is_traded(record):
    return bool(filled_orders(record))


# Reading Kalshi

def fetch_markets(**query):
    url = f"{KALSHI_MARKETS}?{urllib.parse.urlencode(query)}"
    for attempt in range(KALSHI_ATTEMPTS):
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                return json.load(response)["markets"]
        except urllib.error.HTTPError as error:
            if error.code != 429 or attempt == KALSHI_ATTEMPTS - 1:
                raise
            time.sleep(2 ** attempt)


def map_one_event(record):
    return record["event_ticker"].replace("GAME-", "MAP-", 1) + "-1"


def map_one_winner(record, get_markets=fetch_markets):
    winners = [m for m in get_markets(event_ticker=map_one_event(record)) if m.get("result") == "yes"]
    return winners[0]["custom_strike"]["esports_competitor"] if winners else None


def market_results(record, get_markets=fetch_markets):
    tickers = sorted({order["ticker"] for order in filled_orders(record)})
    return {m["ticker"]: m.get("result") for m in get_markets(tickers=",".join(tickers))} if tickers else {}


# Looking for problems

def signed_dollars(amount):
    return f"{'-' if amount < 0 else '+'}${abs(amount):.2f}"


def order_pnl_dollars(order, result):
    payout_cents = 100 if result == "yes" else 0
    direction = 1 if order.get("book_side", "ask") == "bid" else -1
    gross = direction * order["filled_count"] * (payout_cents - order["yes_price_cents"]) / 100
    return gross - (order.get("fees_dollars") or 0)


def pnl_problem(record, results):
    orders = filled_orders(record)
    if record["status"] != "settled" or any(results.get(o["ticker"]) not in ("yes", "no") for o in orders):
        return None
    expected = sum(order_pnl_dollars(order, results[order["ticker"]]) for order in orders)
    if abs(expected - record["pnl_dollars"]) <= PNL_TOLERANCE_DOLLARS:
        return None
    return f"saved profit {signed_dollars(record['pnl_dollars'])} but Kalshi's results give {signed_dollars(expected)}"


def winner_problem(record, actual_winner):
    if not actual_winner or not record.get("winner_competitor_id"):
        return None
    return None if actual_winner == record["winner_competitor_id"] else "used the wrong map-one winner"


def unknown_order_problem(record):
    return "an order was never confirmed" if record["status"] == "unconfirmed" else None


def find_problems(record, get_markets=fetch_markets):
    actual_winner = map_one_winner(record, get_markets) if record.get("winner_competitor_id") else None
    found = (
        winner_problem(record, actual_winner),
        pnl_problem(record, market_results(record, get_markets)),
        unknown_order_problem(record),
    )
    return [problem for problem in found if problem]


# Totals

def describe_strategy(strategy, records):
    settled = [r for r in records if is_traded(r) and r["status"] == "settled"]
    profits = [r["pnl_dollars"] for r in settled]
    wins = sum(profit > 0 for profit in profits)
    average_cents = 100 * sum(profits) / len(profits) if profits else 0
    return (f"{strategy}: {len(records)} matches seen, {len(settled)} settled trades, {wins} profitable, "
            f"{signed_dollars(sum(profits))} total, {average_cents:+.1f} cents per traded match")


def match_name(record):
    return f"{record.get('match_title') or ''} {record['event_ticker']}".strip()


def needs_check(record):
    """Includes matches where orders were sent but never filled."""
    return bool(record.get("orders_placed") or record.get("placed_at")) or record["status"] == "unconfirmed"


def show_totals():
    for strategy in STRATEGIES:
        records = live_records(strategy)
        print(describe_strategy(strategy, records))
        for record in filter(needs_check, records):
            for problem in find_problems(record):
                print(f"  CHECK {match_name(record)}: {problem}")


# One match

def parse_time(timestamp):
    """Records hold ISO text, except the rebound signal time, which is Unix seconds."""
    if isinstance(timestamp, (int, float)):
        return datetime.fromtimestamp(timestamp, timezone.utc)
    return datetime.strptime(timestamp[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)


def activity_times(records):
    return [parse_time(record[field]) for record in records for field in ACTIVITY_FIELDS if record.get(field)]


def aws_json(*arguments):
    command = [aws_executable(), *arguments, "--region", REGION, "--no-cli-pager", "--output", "json"]
    result = subprocess.run(command, capture_output=True, text=True, timeout=120)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "the aws command failed")
    return json.loads(result.stdout)


def application_log_groups():
    groups = aws_json("logs", "describe-log-groups", "--log-group-name-prefix", LOG_GROUP_PREFIX)["logGroups"]
    return [g["logGroupName"] for g in groups if g["logGroupName"].endswith("/application")]


def match_code(record):
    return record["event_ticker"].split("-", 1)[1]


def log_window(records):
    """First and last moment to search, in milliseconds."""
    times = activity_times(records)
    return [str(int(t.timestamp() * 1000)) for t in (min(times), max(times) + timedelta(hours=LOG_HOURS_AFTER))]


def log_lines(records):
    window = log_window(records)
    return [
        event["message"]
        for group in application_log_groups()
        for event in aws_json(
            "logs", "filter-log-events", "--log-group-name", group, "--start-time", window[0],
            "--end-time", window[1], "--filter-pattern", f'"{match_code(records[0])}"',
        )["events"]
    ]


def sent_order(line):
    """The order in a log line, or None. Unfilled orders survive only in the logs."""
    if ORDER_LOG_MARKER not in line:
        return None
    return {**ast.literal_eval(line.split(ORDER_LOG_MARKER, 1)[1]), "sent_at": line[11:19]}


def describe_sent_order(order, filled):
    outcome = "FILLED" if order["client_order_id"] in filled else "not filled"
    action = "buy " if order["side"] == "bid" else "sell"
    return f"  {order['sent_at']}  {action} {order['ticker']} at {round(100 * float(order['price']))}c  {outcome}"


def best_prices(snapshot):
    return tuple(levels[0][0] if levels else None for levels in (snapshot["yes_bids"], snapshot["yes_asks"]))


def describe_book(snapshot):
    bid, ask = best_prices(snapshot)
    return f"  {snapshot['SK'][11:19]}  {snapshot['ticker']}  bid {bid}  ask {ask}"


def price_changes(snapshots):
    """Drops snapshots that repeat the previous best prices of the same market."""
    latest, changes = {}, []
    for snapshot in filter(lambda s: "yes_bids" in s, snapshots):
        best = best_prices(snapshot)
        if latest.get(snapshot["ticker"]) != best:
            changes.append(snapshot)
        latest[snapshot["ticker"]] = best
    return changes


def show_record(strategy, record, sent):
    reason = record.get("miss_reason") or record.get("cancel_reason") or ""
    filled = {order["client_order_id"] for order in filled_orders(record)}
    tickers = {order["ticker"] for order in orders_of(record)}
    print(f"\n{strategy}: {record['status']} {reason}  profit {record.get('pnl_dollars')}")
    for problem in find_problems(record):
        print(f"  CHECK {problem}")
    for order in sent:
        if belongs_to(strategy, order, tickers):
            print(describe_sent_order(order, filled))


def belongs_to(strategy, order, tickers):
    is_match_market = "GAME-" in order["ticker"]
    return order["ticker"] in tickers if is_match_market else strategy == "map_break_quotes"


def show_match(text):
    found = [(s, r) for s in STRATEGIES for r in live_records(s) if text.lower() in match_name(r).lower()]
    for event_ticker in sorted({record["event_ticker"] for _, record in found}):
        show_event([(s, r) for s, r in found if r["event_ticker"] == event_ticker])
    if not found:
        print(f"No live record matches {text!r}.")


def show_event(entries):
    records = [record for _, record in entries]
    lines = log_lines(records)
    sent = [order for order in map(sent_order, lines) if order]
    print(f"\n=== {max(map(match_name, records), key=len)} (times in UTC)")
    for strategy, entry in entries:
        show_record(strategy, entry, sent)
    print("\nErrors in the log:")
    print("\n".join(f"  {line[:300]}" for line in lines if " ERROR " in line) or "  none")
    print("\nPrice changes seen:")
    for snapshot in price_changes(query_partition(f"TAPE#{records[0]['event_ticker']}")):
        print(describe_book(snapshot))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--match", help="part of a match title or event ticker")
    arguments = parser.parse_args()
    show_match(arguments.match) if arguments.match else show_totals()
    return 0


if __name__ == "__main__":
    sys.exit(main())
