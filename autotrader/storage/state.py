from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Attr, Key
from botocore.exceptions import ClientError

def _position_key(event_ticker: str) -> dict:
    return {"PK": f"POSITION#{event_ticker}", "SK": "POSITION"}


def _scan_key(event_ticker: str, scanned_at: str) -> dict:
    return {"PK": f"SCAN#{event_ticker}", "SK": scanned_at}


def to_dynamo(value):
    """boto3's resource API rejects native floats."""
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {key: to_dynamo(item) for key, item in value.items()}
    if isinstance(value, list):
        return [to_dynamo(item) for item in value]
    return value


def from_dynamo(value):
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {key: from_dynamo(item) for key, item in value.items()}
    if isinstance(value, list):
        return [from_dynamo(item) for item in value]
    return value


def _signal_key(signal: dict) -> dict:
    return {"PK": f"SIGNAL#{signal['strategy']}", "SK": signal["event_ticker"]}


class Store:
    def __init__(self, table_name: str, region_name: str = "us-east-1"):
        # Unlike Lambda, App Runner containers don't get AWS_REGION injected
        # automatically — boto3 raises NoRegionError without an explicit
        # region_name (confirmed by running the built image locally with no
        # region configured).
        self.table = boto3.resource("dynamodb", region_name=region_name).Table(table_name)

    def get_position(self, event_ticker: str) -> dict | None:
        return self.table.get_item(Key=_position_key(event_ticker)).get("Item")

    def put_position(self, event_ticker: str, position: dict) -> None:
        self.table.put_item(Item={**_position_key(event_ticker), **position})

    def list_positions(self) -> list[dict]:
        return self._scan_table(Attr("PK").begins_with("POSITION#"))

    def list_open_positions(self) -> list[dict]:
        # Filtered by DynamoDB: this runs every second, and decoding the whole
        # table each time stalls the service's small CPU.
        return self._scan_table(Attr("PK").begins_with("POSITION#") & Attr("status").eq("open"))

    def put_market_scan(self, event_ticker: str, scanned_at: str, item: dict) -> None:
        self.table.put_item(Item={**_scan_key(event_ticker, scanned_at), **item})

    def list_market_scans(self) -> list[dict]:
        return self._scan_table(Attr("PK").begins_with("SCAN#"))

    # Strategy records live in one partition per strategy so they can be
    # queried every tick without scanning the whole table.

    def create_signal(self, signal: dict) -> bool:
        """False if this strategy already has a record for the match."""
        item = {**signal, **_signal_key(signal)}
        return self._put_if(item, Attr("PK").not_exists())

    def save_signal(self, signal: dict, expected_status: str) -> bool:
        """Compare-and-set on status; False if another writer moved it first."""
        item = {**signal, **_signal_key(signal)}
        return self._put_if(item, Attr("status").eq(expected_status))

    def save_signal_revision(self, signal: dict) -> bool:
        """For records rewritten many times in one status: False if another
        worker saved since this copy was read."""
        read_revision = signal["revision"]
        signal["revision"] = read_revision + 1
        return self._put_if({**signal, **_signal_key(signal)}, Attr("revision").eq(read_revision))

    def list_signals(self, strategy: str) -> list[dict]:
        return self._query_partition(f"SIGNAL#{strategy}")

    def claim_live_event(self, event_ticker: str, strategy: str) -> bool:
        """Reserve a match for one live strategy, including after a restart.

        Claims deliberately never expire: an unknown order or held position must
        not become invisible to another strategy before the match resolves.
        """
        item = {"PK": f"LIVE_EVENT#{event_ticker}", "SK": "CLAIM", "strategy": strategy}
        return self._put_if(item, Attr("PK").not_exists())

    def record_gap(self, strategy: str, event_ticker: str, reason: str, observed_at: str) -> None:
        """Kept once per match and reason: the first time it was seen."""
        item = {"PK": f"GAP#{strategy}", "SK": f"{event_ticker}#{reason}", "event_ticker": event_ticker,
                "reason": reason, "observed_at": observed_at}
        self._put_if(item, Attr("PK").not_exists())

    def list_gaps(self, strategy: str) -> list[dict]:
        return self._query_partition(f"GAP#{strategy}")

    def put_tape(self, event_ticker: str, observed_at: str, snapshot: dict) -> None:
        self.table.put_item(Item=to_dynamo({"PK": f"TAPE#{event_ticker}", "SK": observed_at, **snapshot}))

    def _put_if(self, item: dict, condition) -> bool:
        try:
            self.table.put_item(Item=to_dynamo(item), ConditionExpression=condition)
        except ClientError as error:
            if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise
        return True

    def _query_partition(self, partition_key: str) -> list[dict]:
        query = {"KeyConditionExpression": Key("PK").eq(partition_key), "ConsistentRead": True}
        items = []
        while True:
            response = self.table.query(**query)
            items.extend(response.get("Items", []))
            if "LastEvaluatedKey" not in response:
                return [from_dynamo(item) for item in items]
            query["ExclusiveStartKey"] = response["LastEvaluatedKey"]

    def _scan_table(self, condition) -> list[dict]:
        query = {"FilterExpression": condition}
        items = []
        while True:
            response = self.table.scan(**query)
            items.extend(response.get("Items", []))
            if "LastEvaluatedKey" not in response:
                return items
            query["ExclusiveStartKey"] = response["LastEvaluatedKey"]
