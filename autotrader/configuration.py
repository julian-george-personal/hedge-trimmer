"""Load the checked-in config. Run python -m autotrader.configuration to validate it."""

import json
import math
import sys
from pathlib import Path
from typing import Literal, get_args, get_origin, get_type_hints

from autotrader.storage.config import StrategySettings
from autotrader.strategies.registry import STRATEGIES

CONFIG_PATH = Path(__file__).with_name("strategy_config.json")


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        result[key] = value
    return result


def _valid_value(value, annotation):
    if get_origin(annotation) is Literal:
        return value in get_args(annotation)
    if annotation is int:
        return type(value) is int and value > 0
    if annotation is float:
        return type(value) in (float, int) and math.isfinite(value) and value >= 0
    return False


def _parse_settings(name, schema, values):
    if not isinstance(values, dict):
        raise ValueError(f"{name} must be an object")
    hints = get_type_hints(schema)
    for key, value in values.items():
        if key not in hints or not _valid_value(value, hints[key]):
            raise ValueError(f"{name}.{key}: unknown setting or invalid value")
    try:
        return schema(**values)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{name}: {error}") from error


def load_config(path: Path = CONFIG_PATH) -> dict[str, StrategySettings]:
    document = json.loads(path.read_text(), object_pairs_hook=_unique_keys)
    if not isinstance(document, dict) or set(document) != {"strategies"}:
        raise ValueError("expected a top-level strategies object")
    entries = document["strategies"]
    if not isinstance(entries, dict) or set(entries) != set(STRATEGIES):
        raise ValueError(f"configure each registered strategy exactly once: {', '.join(STRATEGIES)}")
    return {name: _parse_settings(name, definition.settings, entries[name]) for name, definition in STRATEGIES.items()}


if __name__ == "__main__":
    try:
        config = load_config(Path(sys.argv[1])) if len(sys.argv) > 1 else load_config()
    except (ValueError, OSError) as error:
        sys.exit(str(error))
    for name, settings in config.items():
        print(f"{name}: {settings.mode}, ${settings.bet_per_match_dollars:g} per match")
