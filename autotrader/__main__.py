import logging
import os
import sys
import threading

from autotrader.clients.kalshi import KalshiClient
from autotrader.configuration import load_config
from autotrader.orders.engine import ACTIVE_STATUSES
from autotrader.storage.state import Store
from autotrader.strategies.registry import STRATEGIES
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

def _reserve_existing_live_events(store: Store) -> None:
    """Protect positions created before match reservations were introduced."""
    for position in store.list_positions():
        if position.get("status") == "open" and not position.get("dry_run"):
            store.claim_live_event(position["PK"].removeprefix("POSITION#"), "prematch")
    for strategy, definition in STRATEGIES.items():
        if not definition.records_signals:
            continue
        for record in store.list_signals(strategy):
            if record.get("mode") == "live" and record.get("status") in ACTIVE_STATUSES:
                store.claim_live_event(record["event_ticker"], record["strategy"])


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config = load_config()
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
    for name, definition in STRATEGIES.items():
        client = KalshiClient(env["KALSHI_KEY_ID"], env["KALSHI_PRIVATE_KEY_PEM"])
        store = Store(env["DYNAMO_TABLE_NAME"], region_name=aws_region)
        runner = Runner(definition.build(client, store, series_ticker, env), config[name])
        threading.Thread(target=runner.run, daemon=True, name=name).start()

    web_store = Store(env["DYNAMO_TABLE_NAME"], region_name=aws_region)
    serve(web_store, config, env["BASIC_AUTH_USERNAME"], env["BASIC_AUTH_PASSWORD"], port)


if __name__ == "__main__":
    main()
