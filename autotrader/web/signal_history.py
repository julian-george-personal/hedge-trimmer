"""Shared dashboard table for post-only strategies."""

import html
from datetime import datetime, timezone

from autotrader.orders.timeutil import from_iso
from autotrader.strategies.map_one_fade.report import summarize, trading_day

MAX_SIGNAL_ROWS = 200
_HEADERS = ("Day", "Match", "Mode", "Status", "Price", "Filled", "Result delay", "Fees", "Net P&L", "Detail")


def _money(value) -> str:
    if value is None:
        return "-"
    return f"{'-' if value < 0 else '+'}${abs(value):.2f}"


def _row(cells: list[str]) -> str:
    return "<tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>"


def _table(headers: tuple[str, ...], rows: list[str]) -> str:
    head = "".join(f"<th>{header}</th>" for header in headers)
    empty = f'<tr><td colspan="{len(headers)}">nothing yet</td></tr>'
    return f"<table><tr>{head}</tr>{''.join(rows) or empty}</table>"


def _observed_at(signal: dict) -> str:
    if "result_received_at" in signal:
        return signal["result_received_at"]
    return datetime.fromtimestamp(signal["signal_at"], timezone.utc).isoformat()


def _signal_row(signal: dict, price_key: str) -> str:
    delay = None
    if "map_end_at" in signal:
        delay = (from_iso(signal["result_received_at"]) - from_iso(signal["map_end_at"])).total_seconds()
    price = signal.get(price_key)
    detail = signal.get("miss_reason") or signal.get("cancel_reason") or ""
    if signal.get("data_gaps"):
        detail = f"{detail} (data gaps: {len(signal['data_gaps'])})".strip()
    filled = f"{signal.get('filled_count', 0):g}/{signal['contracts']}" if signal.get("contracts") else "-"
    return _row([
        trading_day({"result_received_at": _observed_at(signal)}),
        f"{html.escape(signal.get('match_title', signal['event_ticker']))}<br><span class=\"reason\">{html.escape(signal.get('ticker', signal['event_ticker']))}</span>",
        signal["mode"],
        signal["status"],
        f"{price}&cent;" if price is not None else "-",
        filled,
        f"{delay:.0f}s" if delay is not None else "-",
        f"${signal.get('fees_dollars', 0):.4f}",
        _money(signal.get("pnl_dollars")),
        html.escape(detail),
    ])


def _day_rows(signals: list[dict]) -> list[str]:
    days: dict[tuple[str, str], list[dict]] = {}
    for signal in signals:
        days.setdefault((trading_day({"result_received_at": _observed_at(signal)}), signal["mode"]), []).append(signal)
    rows = []
    for (day, mode), group in sorted(days.items(), reverse=True):
        total = summarize(group)
        rows.append(_row([
            day, mode, str(total["signals"]), str(total["orders"]), str(total["filled_orders"]),
            _money(total["net_pnl_dollars"]), _money(total["net_pnl_per_signal_dollars"]),
        ]))
    return rows


def render_signal_section(label: str, price_side: str, signals: list[dict], gaps: list[dict], mode: str) -> str:
    price_key = f"{price_side.lower()}_price_cents"
    headers = (*_HEADERS[:4], f"{price_side} price", *_HEADERS[5:])
    newest_first = sorted(signals, key=_observed_at, reverse=True)
    day_table = _table(
        ("Day", "Mode", "Signals", "Orders", "Filled", "Net P&L (settled)", "Per signal"), _day_rows(signals)
    )
    signal_table = _table(headers, [_signal_row(s, price_key) for s in newest_first[:MAX_SIGNAL_ROWS]])
    missing = ", ".join(f"{html.escape(k)}: {v}" for k, v in sorted(summarize_gaps(gaps).items())) or "none recorded"
    paper_note = '<p class="hint">Paper fills are estimated from simulated queue positions.</p>' if mode == "paper" else ""
    return (
        f'<details class="log-section" open><summary>{html.escape(label)} '
        f'<span class="count">({len(signals)} signals)</span></summary>'
        f'{paper_note}{day_table}{signal_table}<p class="hint">Missing data (matches affected): {missing}</p></details>'
    )


def summarize_gaps(gaps: list[dict]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for gap in gaps:
        counts[gap["reason"]] = counts.get(gap["reason"], 0) + 1
    return counts
