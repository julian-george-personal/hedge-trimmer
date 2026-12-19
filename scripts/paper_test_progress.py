"""Alerts this Mac when the CS2 map-one paper test has enough orders to judge.

Read-only. The pass marks are explained in strategies/cs2-map-one.md.

    python3 scripts/paper_test_progress.py               check, and alert if a milestone is reached
    python3 scripts/paper_test_progress.py --test-alert  show a sample alert and change nothing
"""

import argparse
import json
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

TABLE = "hedge-trimmer-autotrader"
REGION = "us-east-1"
KALSHI_MARKETS = "https://api.elections.kalshi.com/trade-api/v2/markets"
ACKNOWLEDGED_FILE = Path.home() / ".hedge-trimmer" / "paper-test-acknowledged.json"

MILESTONES = (100, 200)
MIN_SPREAD_CENTS = 4
STOP_BELOW_CENTS = -3
PROMPT_RESULT_SECONDS = 60
MIN_PROMPT_SHARE = 0.9
ALERT_WAIT_SECONDS = 60


# Reading the records

def aws_executable():
    return shutil.which("aws") or "/opt/homebrew/bin/aws"


def query_partition(partition):
    command = [
        aws_executable(), "dynamodb", "query", "--region", REGION, "--table-name", TABLE, "--no-cli-pager",
        "--output", "json", "--key-condition-expression", "PK = :pk",
        "--expression-attribute-values", json.dumps({":pk": {"S": partition}}),
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=60)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "the aws command failed")
    return [plain_item(item) for item in json.loads(result.stdout)["Items"]]


def plain_item(item):
    return {name: plain_value(value) for name, value in item.items()}


def plain_value(typed):
    kind, value = next(iter(typed.items()))
    if kind == "N":
        return float(value)
    if kind == "M":
        return plain_item(value)
    if kind == "L":
        return [plain_value(entry) for entry in value]
    return None if kind == "NULL" else value


# Measuring the sample

def is_finished_order(signal):
    return bool(signal.get("placed_at")) and signal["status"] in ("settled", "unfilled")


def follows_frozen_spread(signal):
    return signal["yes_ask_cents"] - signal["yes_bid_cents"] >= MIN_SPREAD_CENTS


def finished_orders(signals):
    return [s for s in signals if s["mode"] == "paper" and is_finished_order(s) and follows_frozen_spread(s)]


def profit_cents_per_contract(order):
    return 100 * (order.get("pnl_dollars") or 0) / order["contracts"]


def average_profit_cents(orders):
    return sum(map(profit_cents_per_contract, orders)) / len(orders) if orders else 0.0


def whole_seconds(timestamp):
    return datetime.strptime(timestamp[:19], "%Y-%m-%dT%H:%M:%S")


def result_delay_seconds(signal):
    return (whole_seconds(signal["result_received_at"]) - whole_seconds(signal["map_end_at"])).total_seconds()


def prompt_result_share(signals):
    delays = [result_delay_seconds(s) for s in signals if s["mode"] == "paper" and s.get("map_end_at")]
    return sum(delay <= PROMPT_RESULT_SECONDS for delay in delays) / len(delays) if delays else 0.0


# Looking for bugs

def expected_pnl_dollars(order):
    payout_cents = 100 if order["market_result"] == "yes" else 0
    gross = order["filled_count"] * (order["yes_price_cents"] - payout_cents) / 100
    return gross - (order.get("fees_dollars") or 0)


def fetch_market(ticker):
    time.sleep(0.15)
    with urllib.request.urlopen(f"{KALSHI_MARKETS}/{ticker}", timeout=30) as response:
        return json.load(response)["market"]


def order_problems(order, market):
    problems = []
    if market["custom_strike"]["esports_competitor"] != order["loser_competitor_id"]:
        problems.append("wrong team")
    if order["status"] == "settled" and market["result"] != order["market_result"]:
        problems.append("settlement differs from Kalshi")
    if order["status"] == "settled" and abs(expected_pnl_dollars(order) - order["pnl_dollars"]) > 0.005:
        problems.append("profit does not match the fills")
    return [f"{order['ticker']}: {problem}" for problem in problems]


def find_problems(signals, orders, get_market=fetch_market):
    unconfirmed = [f"{s['event_ticker']}: order never confirmed" for s in signals if s["status"] == "unconfirmed"]
    return unconfirmed + [p for order in orders for p in order_problems(order, get_market(order["ticker"]))]


# Judging against the pass marks

def verdict(order_count, average_cents, prompt_share, problems):
    if average_cents < STOP_BELOW_CENTS:
        return "STOP: the average loss is past the limit."
    if average_cents <= 0 and order_count >= MILESTONES[-1]:
        return "STOP: still not profitable after the longer test."
    if problems:
        return "NOT YET: fix the problems below first."
    if average_cents <= 0:
        return f"KEEP GOING on paper to {MILESTONES[-1]} orders."
    if prompt_share < MIN_PROMPT_SHARE:
        return "NOT YET: map results arrive too slowly."
    return "PASSED: ready to discuss a $1-per-match real-money trial."


def describe(orders, signals, gaps):
    filled = sum(1 for order in orders if order.get("filled_count"))
    return "\n".join([
        f"Finished paper orders: {len(orders)} ({filled} filled)",
        f"Average profit: {average_profit_cents(orders):+.1f} cents per contract",
        f"Estimated total: ${sum(order.get('pnl_dollars') or 0 for order in orders):+.2f}",
        f"Results within {PROMPT_RESULT_SECONDS}s: {prompt_result_share(signals):.0%}",
        f"Matches with missing data: {len({gap['event_ticker'] for gap in gaps})}",
    ])


def judge(orders, signals, problems):
    decision = verdict(len(orders), average_profit_cents(orders), prompt_result_share(signals), problems)
    return "\n".join([decision, *problems[:5]])


# Alerting

def reached_milestone(order_count, acknowledged):
    reached = [m for m in MILESTONES if order_count >= m]
    return reached[-1] if reached and reached[-1] not in acknowledged else None


def load_acknowledged():
    return json.loads(ACKNOWLEDGED_FILE.read_text()) if ACKNOWLEDGED_FILE.exists() else []


def save_acknowledged(milestones):
    ACKNOWLEDGED_FILE.parent.mkdir(exist_ok=True)
    ACKNOWLEDGED_FILE.write_text(json.dumps(milestones))


def show_alert(title, message):
    """True once someone clicks OK; False if nobody was there to see it."""
    script = (
        "on run argv\n"
        "beep\n"
        "display alert (item 1 of argv) message (item 2 of argv) "
        f'buttons {{"OK"}} default button "OK" giving up after {ALERT_WAIT_SECONDS}\n'
        "return gave up of result\n"
        "end run"
    )
    result = subprocess.run(["osascript", "-e", script, title, message], capture_output=True, text=True)
    return result.returncode == 0 and result.stdout.strip() == "false"


def alert_until_acknowledged(milestone, message, acknowledged):
    if show_alert(f"Hedge Trimmer: {milestone} paper orders", message):
        save_acknowledged([*acknowledged, milestone])
        print("Alert acknowledged.")
    else:
        print("Nobody clicked OK, so the next check will alert again.")


def check_progress():
    signals = query_partition("SIGNAL#map_one_fade")
    gaps = query_partition("GAP#map_one_fade")
    orders = finished_orders(signals)
    summary = describe(orders, signals, gaps)
    print(summary)
    acknowledged = load_acknowledged()
    milestone = reached_milestone(len(orders), acknowledged)
    if milestone is None:
        print("No new milestone, so no alert.")
        return
    message = f"{judge(orders, signals, find_problems(signals, orders))}\n\n{summary}"
    print(message)
    alert_until_acknowledged(milestone, message, acknowledged)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--test-alert", action="store_true")
    if parser.parse_args().test_alert:
        clicked = show_alert("Hedge Trimmer: test alert", "This is how you will hear about 100 paper orders.")
        print("Test alert acknowledged." if clicked else "Test alert was not clicked.")
        return 0
    try:
        check_progress()
    except Exception as error:
        print(f"Check failed: {error}", file=sys.stderr)
        show_alert("Hedge Trimmer: paper test check failed", str(error)[:300])
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
