"""Exchange checks and quote rules shared by post-only strategies."""

from autotrader.orders.timeutil import from_iso

MAX_QUOTE_AGE_SECONDS = 3


def tradability_problem(client, market, now):
    return exchange_problem(client) or market_problem(market, now)


def exchange_problem(client):
    status = client.get_exchange_status()
    if not (status.get("exchange_active") and status.get("trading_active")):
        return "exchange_paused"
    return None


def market_problem(market, now):
    if market.get("status") != "active" or market.get("result"):
        return "market_not_active"
    if from_iso(market["close_time"]) <= now():
        return "market_closed"
    return None


def fee_terms(client, series_ticker, event_ticker):
    event = client.get_event(event_ticker)
    series = client.get_series(series_ticker)
    multiplier = event.get("fee_multiplier_override")
    return {
        "fee_type": event.get("fee_type_override") or series["fee_type"],
        "fee_multiplier": float(series["fee_multiplier"] if multiplier is None else multiplier),
    }


def is_on_grid(price_cents: int, price_ranges: list[dict]) -> bool:
    price = price_cents * 100
    for band in price_ranges:
        start, end, step = (round(float(band[key]) * 10_000) for key in ("start", "end", "step"))
        if step > 0 and start <= price <= end and (price - start) % step == 0:
            return True
    return False
