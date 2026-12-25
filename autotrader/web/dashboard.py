import html
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from autotrader.storage.config import StrategySettings
from autotrader.strategies.registry import STRATEGIES
from autotrader.web.signal_history import render_signal_section

MAX_TRADE_ROWS_DISPLAYED = 200

_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>hedge trimmer dashboard</title>
<style>
  :root {{
    --bg: #ffffff;
    --panel: #ffffff;
    --border: #dde1e8;
    --text: #1b1f27;
    --text-dim: #667085;
    --accent: #2563eb;
    --yes: #15803d;
    --no: #dc2626;
    --warn: #b45309;
  }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; font-size: 14px; background: var(--bg); color: var(--text); max-width: 1400px; margin: 0 auto; padding: 24px 16px 48px; }}
  h1, h2 {{ font-weight: 600; }}
  h1 {{ font-size: 18px; }}
  h2 {{ font-size: 15px; margin-top: 2rem; }}
  a {{ color: var(--accent); text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 0.5rem; }}
  th, td {{ text-align: center; padding: 0.4rem 0.6rem; border-bottom: 1px solid var(--border); font-size: 13px; }}
  th.col-text, td.col-text {{ text-align: left; }}
  th {{ color: var(--text-dim); font-weight: 500; }}
  .hint {{ color: var(--text-dim); font-size: 12px; margin-bottom: 1rem; max-width: 760px; }}
  .badge {{ display: inline-block; padding: 0.15rem 0.5rem; border-radius: 999px; font-size: 11px; font-weight: 600; }}
  .badge.buy {{ background: rgba(224, 177, 63, 0.15); color: var(--warn); }}
  .badge.sell-profit {{ background: rgba(63, 191, 127, 0.12); color: var(--yes); }}
  .badge.sell-loss {{ background: rgba(224, 85, 90, 0.12); color: var(--no); }}
  .badge.sell {{ background: rgba(79, 140, 255, 0.15); color: var(--accent); }}
  .reason {{ color: var(--text-dim); }}
  .dry-run-marker {{ color: var(--warn); cursor: help; }}
  .return-pos {{ color: var(--yes); }}
  .return-neg {{ color: var(--no); }}
  details.log-section {{ margin-top: 2rem; }}
  details.log-section summary {{ cursor: pointer; font-weight: 600; font-size: 15px; padding: 0.5rem 0; list-style: none; }}
  details.log-section summary::-webkit-details-marker {{ display: none; }}
  details.log-section summary::before {{ content: "\\25b8"; display: inline-block; margin-right: 0.4rem; color: var(--text-dim); transition: transform 0.15s ease; }}
  details.log-section[open] summary::before {{ transform: rotate(90deg); }}
  details.log-section summary .count {{ color: var(--text-dim); font-weight: 400; }}
  tr.date-divider td {{ background: rgba(15, 23, 42, 0.035); color: var(--text-dim); font-weight: 600; font-size: 11px; text-transform: uppercase; letter-spacing: 0.05em; padding: 0.5rem 0.6rem; text-align: left; }}
</style>
</head>
<body>
<h1>hedge trimmer</h1>

<h2>Active strategies</h2>
<ul>{active_strategies}</ul>

<nav aria-label="Bet history mode">
  <a href="/" {live_current}>Live bets</a> &middot;
  <a href="/?mode=paper" {paper_current}>Paper bets</a>
</nav>

{strategy_sections}

<h2>Open Positions</h2>
<table>
  <tr><th class="col-text">Match</th><th>Bought</th><th>Contracts</th><th>Entry</th></tr>
  {position_rows}
</table>

<details class="log-section">
  <summary>Closed positions <span class="count">({closed_position_count})</span></summary>
  <table>
    <tr><th class="col-text">Match</th><th>Bought / Sold</th><th>Contracts</th><th>Entry</th><th>Exit</th><th>Return</th><th>Reason</th></tr>
    {closed_position_rows}
  </table>
</details>

<details class="log-section">
  <summary>Trading log <span class="count">({trade_count} fills)</span></summary>
  <p class="hint">Prematch buys and sells, most recent first.</p>
  {trade_truncated_note}
  <table>
    <tr><th>Time</th><th>Action</th><th class="col-text">Match</th><th>Ticker</th><th>Contracts</th><th>Price</th><th class="col-text">Detail</th><th>Mode</th></tr>
    {trade_rows}
  </table>
</details>

</body>
</html>
"""

_DRY_RUN_MARKER = '<span class="dry-run-marker" title="Dry run — no real order was placed">*</span>'

_OPEN_ROW = (
    "<tr><td class=\"col-text\">{match_label}{dry_run_marker}<br><span class=\"reason\">{ticker}</span></td>"
    "<td>{buy_time}</td>"
    "<td>{contracts}</td>"
    "<td>${entry:.2f}</td></tr>"
)

_CLOSED_ROW = (
    "<tr><td class=\"col-text\">{match_label}{dry_run_marker}<br><span class=\"reason\">{ticker}</span></td>"
    "<td>{buy_time}<br>{sell_time}</td>"
    "<td>{contracts}</td>"
    "<td>${entry:.2f}</td><td>{exit}</td>"
    "<td>{return_cell}</td><td>{reason}</td></tr>"
)

def _return_cell(entry_price: float, exit_price: float | None, contracts: int) -> str:
    if exit_price is None or not entry_price:
        return "-"
    dollars = (exit_price - entry_price) * contracts
    percent = (exit_price - entry_price) / entry_price * 100
    css_class = "return-pos" if dollars >= 0 else "return-neg"
    sign = "+" if dollars >= 0 else "-"
    return (
        f'<span class="{css_class}">{sign}${abs(dollars):.2f}</span>'
        f'<br><span class="reason">{percent:+.0f}%</span>'
    )


def _match_label(position: dict) -> str:
    bet_team = position.get("team_name") or "-"
    team_names = position.get("team_names")
    if team_names and len(team_names) == 2:
        return f"{html.escape(team_names[0])} vs {html.escape(team_names[1])} ({html.escape(bet_team)})"
    return html.escape(bet_team)


def _open_position_row(position: dict) -> str:
    return _OPEN_ROW.format(
        match_label=_match_label(position),
        dry_run_marker=_DRY_RUN_MARKER if position.get("dry_run", True) else "",
        ticker=html.escape(position.get("ticker", "")),
        contracts=position.get("contracts", 0),
        entry=float(position.get("entry_price_dollars", 0)),
        buy_time=html.escape(_time_only(position.get("entry_time", ""))),
    )


def _closed_position_row(position: dict) -> str:
    entry_price = float(position.get("entry_price_dollars", 0))
    exit_price = position.get("exit_price_dollars")
    exit_price_float = float(exit_price) if exit_price is not None else None
    contracts = int(position.get("contracts", 0))
    return _CLOSED_ROW.format(
        match_label=_match_label(position),
        dry_run_marker=_DRY_RUN_MARKER if position.get("dry_run", True) else "",
        ticker=html.escape(position.get("ticker", "")),
        contracts=contracts,
        entry=entry_price,
        buy_time=html.escape(_time_only(position.get("entry_time", ""))),
        exit=f"${exit_price_float:.2f}" if exit_price_float is not None else "-",
        sell_time=html.escape(_time_only(position.get("exit_time", ""))) if position.get("exit_time") else "-",
        return_cell=_return_cell(entry_price, exit_price_float, contracts),
        reason=html.escape(str(position.get("exit_reason", "-"))),
    )


def _as_float(value) -> float | None:
    return float(value) if isinstance(value, Decimal) else value


_ACTION_NOTES = {
    "skipped_too_small": "bet size too small to buy 1 contract — no position taken",
    "order_failed": "order placement failed — no position taken (see server logs)",
}


def _parse_local(iso_timestamp: str) -> datetime | None:
    try:
        return datetime.fromisoformat(iso_timestamp).astimezone(ZoneInfo("America/New_York"))
    except ValueError:
        return None


def _time_only(iso_timestamp: str) -> str:
    dt = _parse_local(iso_timestamp)
    return dt.strftime("%H:%M:%S %Z") if dt else iso_timestamp


def _date_key(iso_timestamp: str) -> str:
    dt = _parse_local(iso_timestamp)
    return dt.strftime("%Y-%m-%d") if dt else iso_timestamp


def _ordinal(day: int) -> str:
    suffix = "th" if 11 <= day % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
    return f"{day}{suffix}"


def _date_divider_label(iso_timestamp: str) -> str:
    dt = _parse_local(iso_timestamp)
    return f"{dt.strftime('%B')} {_ordinal(dt.day)}, {dt.year}" if dt else iso_timestamp


def _grouped_rows(items: list, date_field, row_fn, colspan: int) -> str:
    """Renders `items` (already sorted most-recent-first) as table rows with
    a divider row inserted whenever the calendar date (from `date_field`,
    America/New_York) changes, so datetime columns in `row_fn` only need to
    show a time — the divider carries the date."""
    parts = []
    last_key = None
    for item in items:
        timestamp = date_field(item)
        key = _date_key(timestamp)
        if key != last_key:
            parts.append(f'<tr class="date-divider"><td colspan="{colspan}">{html.escape(_date_divider_label(timestamp))}</td></tr>')
            last_key = key
        parts.append(row_fn(item))
    return "".join(parts)


_TRADE_ROW = (
    "<tr><td>{time}</td>"
    "<td><span class=\"badge {badge_class}\">{action_label}</span></td>"
    "<td class=\"col-text\">{team_name}<br><span class=\"reason\">{event_ticker}</span></td>"
    "<td>{ticker}</td><td>{contracts}</td><td>${price:.2f}</td>"
    "<td class=\"reason col-text\">{detail}</td><td>{mode}</td></tr>"
)

_SELL_BADGE_CLASSES = {"take_profit": "sell-profit", "stop_loss": "sell-loss"}


def _position_trade_events(position: dict) -> list[dict]:
    event_ticker = position["PK"].removeprefix("POSITION#")
    mode = "dry-run" if position.get("dry_run", True) else "live"
    events = [
        {
            "time": position.get("entry_time", ""),
            "badge_class": "buy",
            "action_label": "Buy",
            "team_name": position.get("team_name", ""),
            "event_ticker": event_ticker,
            "ticker": position.get("ticker", ""),
            "contracts": position.get("contracts", ""),
            "price": _as_float(position.get("entry_price_dollars")) or 0.0,
            "detail": f"order {html.escape(str(position['order_id']))}" if position.get("order_id") else "-",
            "mode": mode,
        }
    ]
    if position.get("status") == "closed":
        reason = html.escape(position.get("exit_reason") or "-")
        order_id = html.escape(str(position["exit_order_id"])) if position.get("exit_order_id") else None
        events.append(
            {
                "time": position.get("exit_time", ""),
                "badge_class": _SELL_BADGE_CLASSES.get(position.get("exit_reason"), "sell"),
                "action_label": "Sell",
                "team_name": position.get("team_name", ""),
                "event_ticker": event_ticker,
                "ticker": position.get("ticker", ""),
                "contracts": position.get("contracts", ""),
                "price": _as_float(position.get("exit_price_dollars")) or 0.0,
                "detail": f"{reason} &middot; order {order_id}" if order_id else reason,
                "mode": mode,
            }
        )
    return events


def _trade_row(event: dict) -> str:
    return _TRADE_ROW.format(
        time=html.escape(_time_only(event["time"])),
        badge_class=event["badge_class"],
        action_label=event["action_label"],
        team_name=html.escape(event["team_name"]),
        event_ticker=html.escape(event["event_ticker"]),
        ticker=html.escape(event["ticker"]),
        contracts=event["contracts"],
        price=event["price"],
        detail=event["detail"],
        mode=event["mode"],
    )


def _active_strategies(config: dict[str, StrategySettings]) -> str:
    return "".join(
        f"<li>{html.escape(STRATEGIES[name].label)} &middot; {settings.mode} "
        f"&middot; ${settings.bet_per_match_dollars:g} per match</li>"
        for name, settings in config.items() if settings.enabled
    ) or "<li>None</li>"


def render_dashboard(
    config: dict[str, StrategySettings],
    positions: list[dict],
    signals: dict[str, list[dict]],
    gaps: dict[str, list[dict]],
    mode: str = "live",
) -> str:
    paper = mode == "paper"
    positions = [p for p in positions if p.get("dry_run", True) == paper]
    sorted_positions = sorted(positions, key=lambda p: p.get("entry_time", ""), reverse=True)
    active_positions = [p for p in sorted_positions if p.get("status") != "closed"]
    closed_positions = [p for p in sorted_positions if p.get("status") == "closed"]
    trade_events = sorted(
        (event for position in positions for event in _position_trade_events(position)),
        key=lambda e: e["time"],
        reverse=True,
    )
    shown_trades = trade_events[:MAX_TRADE_ROWS_DISPLAYED]
    trade_truncated_note = (
        f'<p class="hint">Showing the {MAX_TRADE_ROWS_DISPLAYED} most recent of {len(trade_events)} fills.</p>'
        if len(trade_events) > MAX_TRADE_ROWS_DISPLAYED
        else ""
    )
    return _PAGE.format(
        active_strategies=_active_strategies(config),
        live_current='aria-current="page"' if not paper else "",
        paper_current='aria-current="page"' if paper else "",
        strategy_sections="".join(
            render_signal_section(
                STRATEGIES[name].label, STRATEGIES[name].price_side, [record for record in records if record["mode"] == mode],
                gaps.get(name, []), mode,
            )
            for name, records in signals.items()
        ),
        position_rows=_grouped_rows(active_positions, lambda p: p.get("entry_time", ""), _open_position_row, 4)
        or "<tr><td colspan=4>none open</td></tr>",
        closed_position_count=len(closed_positions),
        closed_position_rows=_grouped_rows(closed_positions, lambda p: p.get("entry_time", ""), _closed_position_row, 7)
        or "<tr><td colspan=7>none yet</td></tr>",
        trade_count=len(trade_events),
        trade_truncated_note=trade_truncated_note,
        trade_rows=_grouped_rows(shown_trades, lambda e: e["time"], _trade_row, 8) or "<tr><td colspan=8>no trades yet</td></tr>",
    )
