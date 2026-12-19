"""In-memory stand-ins for Kalshi, DynamoDB and the clock."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import requests

from autotrader.orders.timeutil import to_iso
from autotrader.storage.config import load_config, save_config
from autotrader.storage.state import Store

EVENT = "KXCS2GAME-26DEC19AAABBB"
MAP_EVENT = "KXCS2MAP-26DEC19AAABBB-1"
TEAM_A, TEAM_B = "uuid-team-a", "uuid-team-b"
TICKER_A, TICKER_B = EVENT + "-AAA", EVENT + "-BBB"
START = datetime(2026, 12, 19, 18, 0, tzinfo=timezone.utc)


class Clock:
    def __init__(self):
        self.now = START

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)


def _reject_floats(value):
    if isinstance(value, float):
        raise TypeError("Float types are not supported")
    children = value.values() if isinstance(value, dict) else value if isinstance(value, list) else []
    for child in children:
        _reject_floats(child)


def _condition_holds(condition, existing) -> bool:
    expression = condition.get_expression()
    if expression["operator"] == "AND":
        return all(_condition_holds(part, existing) for part in expression["values"])
    attribute = expression["values"][0].name
    if expression["operator"] == "attribute_not_exists":
        return existing is None or attribute not in existing
    if expression["operator"] == "begins_with":
        return existing is not None and existing.get(attribute, "").startswith(expression["values"][1])
    return existing is not None and existing.get(attribute) == expression["values"][1]


class FakeTable:
    def __init__(self):
        self.items = {}

    def put_item(self, Item, ConditionExpression=None):
        _reject_floats(Item)
        key = (Item["PK"], Item["SK"])
        if ConditionExpression is not None and not _condition_holds(ConditionExpression, self.items.get(key)):
            from botocore.exceptions import ClientError

            raise ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "PutItem")
        self.items[key] = dict(Item)

    def get_item(self, Key):
        item = self.items.get((Key["PK"], Key["SK"]))
        return {"Item": dict(item)} if item else {}

    def scan(self, FilterExpression):
        return {"Items": [dict(v) for v in self.items.values() if _condition_holds(FilterExpression, v)]}

    def query(self, KeyConditionExpression, **_):
        partition = KeyConditionExpression.get_expression()["values"][1]
        return {"Items": [dict(v) for k, v in sorted(self.items.items()) if k[0] == partition]}


def make_store() -> Store:
    store = Store.__new__(Store)
    store.table = FakeTable()
    return store


def configure(store, **changes):
    save_config(store, load_config(store).with_updates(**changes))
    return load_config(store)


def market(ticker, competitor, name, **changes):
    return {
        "ticker": ticker,
        "event_ticker": EVENT,
        "status": "active",
        "result": "",
        "yes_sub_title": name,
        "custom_strike": {"esports_competitor": competitor},
        "close_time": to_iso(START + timedelta(days=1)),
        "price_ranges": [{"start": "0.0000", "end": "1.0000", "step": "0.0100"}],
        **changes,
    }


def milestone(**details):
    return {
        "id": "milestone-1",
        "type": "esports_match",
        "title": "Alpha vs Bravo",
        "start_date": to_iso(START - timedelta(hours=1)),
        "primary_event_tickers": [EVENT],
        "details": {
            "game": "CS2",
            "num_periods": 3,
            "main_game_event_ticker": EVENT,
            "home_competitor_id": TEAM_A,
            "away_competitor_id": TEAM_B,
            **details,
        },
    }


def live_data(map_end_at, home_won=True, **changes):
    """Map one finished; team A is home."""
    def side(won, rounds):
        stats = {"map_end_at": map_end_at, "map_forfeit": 0, "map_name": "Mirage", "winner": int(won)}
        return int(won), {"period_1": rounds}, [{"period": "period_1", "stats": stats}]

    home_score, home_periods, home_stats = side(home_won, 13 if home_won else 7)
    away_score, away_periods, away_stats = side(not home_won, 7 if home_won else 13)
    return {
        "format": "BO3", "home_score": home_score, "away_score": away_score,
        "home_periods": home_periods, "away_periods": away_periods,
        "home_stats": home_stats, "away_stats": away_stats, **changes,
    }


def book(yes_bid=40, yes_ask=50, ask_depth=0, bid_depth=100):
    asks = [[f"{(100 - yes_ask) / 100:.4f}", "100.00"]]
    if ask_depth:  # size already offered one cent inside the ask
        asks.append([f"{(101 - yes_ask) / 100:.4f}", f"{ask_depth:.2f}"])
    return {"orderbook_fp": {"yes_dollars": [[f"{yes_bid / 100:.4f}", f"{bid_depth:.2f}"]], "no_dollars": asks}}


def http_error(status, body=""):
    response = requests.Response()
    response.status_code = status
    response._content = body.encode()
    return requests.HTTPError(body, response=response)


class FakeKalshi:
    def __init__(self, clock):
        self.clock = clock
        # Team B (the map-one loser by default) is YES bid 40 / ask 50.
        self.markets = {
            TICKER_A: market(TICKER_A, TEAM_A, "Alpha"),
            TICKER_B: market(TICKER_B, TEAM_B, "Bravo"),
        }
        self.map_markets = []
        self.books = {TICKER_A: book(), TICKER_B: book()}
        self.trades = []
        self.live = {}
        self.milestones = [milestone()]
        self.orders = {}
        self.fills = []
        self.create_calls = []
        self.create_error = None
        self.cancel_calls = []
        self.fee_type = "quadratic"
        self.orderbook_delay = 0

    def trade(self, price_cents, count, ticker=TICKER_B, taker_side="bid", **changes):
        self.trades.append({
            "trade_id": f"t{len(self.trades)}", "ticker": ticker, "created_time": to_iso(self.clock()),
            "yes_price_dollars": f"{price_cents / 100:.4f}", "count_fp": f"{count:.2f}",
            "taker_book_side": taker_side, **changes,
        })

    def open_markets(self, series_ticker):
        return list(self.markets.values())

    def event_markets(self, event_ticker):
        return self.map_markets if event_ticker == MAP_EVENT else list(self.markets.values())

    def get_market(self, ticker):
        return self.markets[ticker]

    def get_event(self, event_ticker):
        return {"event_ticker": event_ticker}

    def get_series(self, series_ticker):
        return {"fee_type": self.fee_type, "fee_multiplier": 1}

    def get_exchange_status(self):
        return {"exchange_active": True, "trading_active": True}

    def get_orderbook(self, ticker):
        self.clock.advance(self.orderbook_delay)
        return self.books[ticker]

    def get_trades(self, ticker, min_ts, max_ts):
        return [t for t in self.trades if t["ticker"] == ticker]

    def get_milestones(self, event_ticker):
        return self.milestones

    def get_live_data_batch(self, milestone_ids):
        return [{"milestone_id": i, "details": self.live[i]} for i in milestone_ids if i in self.live]

    def create_post_only_order(self, **order):
        self.create_calls.append(order)
        order_id = f"order-{len(self.create_calls)}"
        self.orders[order_id] = {
            "order_id": order_id, "client_order_id": order["client_order_id"], "status": "resting",
            "fill_count_fp": "0.00", "maker_fees_dollars": "0.0000", "taker_fees_dollars": "0.0000",
        }
        if self.create_error:  # the exchange got it, we never heard back
            raise self.create_error
        return {"order_id": order_id}

    def get_orders(self, ticker):
        return list(self.orders.values())

    def get_order(self, order_id):
        return self.orders[order_id]

    def get_fills(self, ticker):
        return self.fills

    def cancel_order(self, order_id, ticker):
        self.cancel_calls.append((order_id, ticker))
        self.orders[order_id]["status"] = "canceled"
