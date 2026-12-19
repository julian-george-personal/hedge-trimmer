"""Dashboard section for the map-one fade strategy."""

import html

from autotrader.orders.timeutil import from_iso
from autotrader.strategies.map_one_fade.report import summarize, trading_day

MAX_SIGNAL_ROWS = 200
_HEADERS = ("Day", "Match", "Mode", "Status", "NO price", "Filled", "Result delay", "Fees", "Net P&L", "Detail")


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


def _signal_row(signal: dict) -> str:
    delay = (from_iso(signal["result_received_at"]) - from_iso(signal["map_end_at"])).total_seconds()
    detail = signal.get("miss_reason") or signal.get("cancel_reason") or ""
    if signal.get("data_gaps"):
        detail = f"{detail} (data gaps: {len(signal['data_gaps'])})".strip()
    filled = f"{signal.get('filled_count', 0):g}/{signal['contracts']}" if signal.get("contracts") else "-"
    return _row([
        trading_day(signal),
        f"{html.escape(signal['match_title'])}<br><span class=\"reason\">{html.escape(signal.get('ticker', signal['event_ticker']))}</span>",
        signal["mode"],
        signal["status"],
        f"{signal['no_price_cents']}&cent;" if signal.get("no_price_cents") else "-",
        filled,
        f"{delay:.0f}s",
        f"${signal.get('fees_dollars', 0):.4f}",
        _money(signal.get("pnl_dollars")),
        html.escape(detail),
    ])


def _day_rows(signals: list[dict]) -> list[str]:
    days: dict[tuple[str, str], list[dict]] = {}
    for signal in signals:
        days.setdefault((trading_day(signal), signal["mode"]), []).append(signal)
    rows = []
    for (day, mode), group in sorted(days.items(), reverse=True):
        total = summarize(group)
        rows.append(_row([
            day, mode, str(total["signals"]), str(total["orders"]), str(total["filled_orders"]),
            _money(total["net_pnl_dollars"]), _money(total["net_pnl_per_signal_dollars"]),
        ]))
    return rows


def render_map_fade_section(signals: list[dict], gaps: list[dict]) -> str:
    newest_first = sorted(signals, key=lambda s: s["result_received_at"], reverse=True)
    day_table = _table(
        ("Day", "Mode", "Signals", "Orders", "Filled", "Net P&L (settled)", "Per signal"), _day_rows(signals)
    )
    signal_table = _table(_HEADERS, [_signal_row(s) for s in newest_first[:MAX_SIGNAL_ROWS]])
    missing = ", ".join(f"{html.escape(k)}: {v}" for k, v in sorted(summarize_gaps(gaps).items())) or "none recorded"
    return (
        f'<details class="log-section" open><summary>Map-one fade <span class="count">({len(signals)} signals)</span></summary>'
        '<p class="hint">Paper results are estimates from a simulated queue position, not real fills. '
        '<a href="/api/map-fade">Full report (JSON)</a></p>'
        f'{day_table}{signal_table}<p class="hint">Missing data (matches affected): {missing}</p></details>'
    )


def summarize_gaps(gaps: list[dict]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for gap in gaps:
        counts[gap["reason"]] = counts.get(gap["reason"], 0) + 1
    return counts
