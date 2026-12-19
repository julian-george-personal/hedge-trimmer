"""Summaries of the strategy's records. Paper figures are estimates."""

from collections import Counter
from zoneinfo import ZoneInfo

from autotrader.orders.timeutil import from_iso

_OPEN_STATUSES = {"pending", "submitting", "resting", "holding", "unconfirmed"}


def trading_day(signal: dict) -> str:
    return from_iso(signal["result_received_at"]).astimezone(ZoneInfo("America/New_York")).strftime("%Y-%m-%d")


def summarize(signals: list[dict]) -> dict:
    filled = [s for s in signals if s.get("filled_count", 0) > 0]
    settled = [s for s in signals if s["status"] == "settled"]
    pnl = sum(s["pnl_dollars"] for s in settled)
    return {
        "signals": len(signals),
        "orders": sum(1 for s in signals if s.get("placed_at")),
        "filled_orders": len(filled),
        "partially_filled_orders": sum(1 for s in filled if s["filled_count"] < s["contracts"]),
        "contracts_filled": round(sum(s["filled_count"] for s in filled), 2),
        "open": sum(1 for s in signals if s["status"] in _OPEN_STATUSES),
        "settled": len(settled),
        "fees_dollars": round(sum(s.get("fees_dollars", 0) for s in filled), 4),
        "net_pnl_dollars": round(pnl, 4),
        "net_pnl_per_signal_dollars": round(pnl / len(signals), 4) if signals else 0.0,
        "missed": dict(Counter(s["miss_reason"] for s in signals if s["status"] == "missed")),
        "with_data_gaps": sum(1 for s in signals if s.get("data_gaps")),
    }


def _grouped(signals: list[dict], key) -> dict:
    groups: dict[str, list[dict]] = {}
    for signal in signals:
        groups.setdefault(key(signal), []).append(signal)
    return {name: summarize(group) for name, group in sorted(groups.items())}


def build_report(signals: list[dict], gaps: list[dict]) -> dict:
    """Paper and live are never added together."""
    report = {}
    for mode in ("paper", "live"):
        of_mode = [s for s in signals if s["mode"] == mode]
        report[mode] = {
            "estimate": mode == "paper",
            "total": summarize(of_mode),
            "by_day": _grouped(of_mode, trading_day),
            "by_match": _grouped(of_mode, lambda s: s["event_ticker"]),
        }
    report["missing_data"] = dict(Counter(gap["reason"] for gap in gaps))
    return report
