import logging
import os
import sys
import threading

from autotrader.clients.kalshi import KalshiClient
from autotrader.clients.pandascore import PandaScoreClient
from autotrader.storage.state import Store
from autotrader.strategies.favorite_rebound.strategy import FavoriteReboundStrategy
from autotrader.strategies import STRATEGY_LABELS
from autotrader.strategies.map_one_fade.feed import KalshiLiveDataFeed
from autotrader.strategies.map_one_fade.strategy import MapOneFadeStrategy
from autotrader.strategies.prematch import PrematchStrategy
from autotrader.trading.loop import Runner
from autotrader.web.server import serve

logger = logging.getLogger("autotrader.main")

REQUIRED_ENV_VARS = [
    "KALSHI_KEY_ID",
    "KALSHI_PRIVATE_KEY_PEM",
    "PANDASCORE_TOKEN",
    "BASIC_AUTH_USERNAME",
    "BASIC_AUTH_PASSWORD",
    "DYNAMO_TABLE_NAME",
]

def _require_env() -> dict[str, str]:
    env = {name: os.environ.get(name) for name in REQUIRED_ENV_VARS}
    missing = [name for name, value in env.items() if not value]
    if missing:
        sys.exit(f"autotrader: missing required environment variables: {', '.join(missing)}")
    return env

def _prematch_runner(env: dict[str, str], series_ticker: str, aws_region: str) -> Runner:
    store = Store(env["DYNAMO_TABLE_NAME"], region_name=aws_region)
    strategy = PrematchStrategy(
        KalshiClient(env["KALSHI_KEY_ID"], env["KALSHI_PRIVATE_KEY_PEM"]),
        PandaScoreClient(env["PANDASCORE_TOKEN"]),
        store,
        series_ticker,
    )
    return Runner(store, [strategy], log_summary=True)


def _map_fade_runner(env: dict[str, str], series_ticker: str, aws_region: str) -> Runner:
    client = KalshiClient(env["KALSHI_KEY_ID"], env["KALSHI_PRIVATE_KEY_PEM"])
    store = Store(env["DYNAMO_TABLE_NAME"], region_name=aws_region)
    return Runner(store, [MapOneFadeStrategy(client, store, KalshiLiveDataFeed(client), series_ticker)])


def _favorite_rebound_runner(env: dict[str, str], series_ticker: str, aws_region: str) -> Runner:
    client = KalshiClient(env["KALSHI_KEY_ID"], env["KALSHI_PRIVATE_KEY_PEM"])
    store = Store(env["DYNAMO_TABLE_NAME"], region_name=aws_region)
    return Runner(store, [FavoriteReboundStrategy(client, store, series_ticker)])


def _reserve_existing_live_events(store: Store) -> None:
    """Protect positions created before match reservations were introduced."""
    for position in store.list_positions():
        if position.get("status") == "open" and not position.get("dry_run"):
            store.claim_live_event(position["PK"].removeprefix("POSITION#"), "prematch")
    for strategy in STRATEGY_LABELS:
        for record in store.list_signals(strategy):
            if record.get("mode") == "live" and record.get("status") in ("submitting", "resting", "holding", "unconfirmed"):
                store.claim_live_event(record["event_ticker"], record["strategy"])


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    env = _require_env()
    series_ticker = os.environ.get("KALSHI_SERIES_TICKER", "KXCS2GAME")
    aws_region = os.environ.get("AWS_REGION", "us-east-1")
    port = int(os.environ.get("PORT", "8080"))

    # Log the effective non-secret config up front — the single most useful
    # thing for diagnosing a deploy that starts but behaves unexpectedly
    # (wrong table, wrong region, wrong series) without needing to guess.
    logger.info(
        "starting autotrader: series_ticker=%s aws_region=%s dynamo_table=%s port=%d",
        series_ticker, aws_region, env["DYNAMO_TABLE_NAME"], port,
    )

    _reserve_existing_live_events(Store(env["DYNAMO_TABLE_NAME"], region_name=aws_region))
    runners = {
        "autotrader-prematch": _prematch_runner(env, series_ticker, aws_region),
        "autotrader-map-fade": _map_fade_runner(env, series_ticker, aws_region),
        "autotrader-favorite-rebound": _favorite_rebound_runner(env, series_ticker, aws_region),
    }
    for name, runner in runners.items():
        threading.Thread(target=runner.run, daemon=True, name=name).start()

    web_store = Store(env["DYNAMO_TABLE_NAME"], region_name=aws_region)
    serve(web_store, env["BASIC_AUTH_USERNAME"], env["BASIC_AUTH_PASSWORD"], port)


if __name__ == "__main__":
    main()
