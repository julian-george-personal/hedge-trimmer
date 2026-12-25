import json
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from autotrader.storage.config import StrategySettings
from autotrader.storage.state import Store
from autotrader.strategies.registry import STRATEGIES
from autotrader.strategies.map_one_fade.report import build_report
from autotrader.strategies.map_one_fade.strategy import MapOneFadeStrategy
from autotrader.web.auth import is_authorized
from autotrader.web.dashboard import render_dashboard

logger = logging.getLogger("autotrader.web")

def build_handler(store: Store, config: dict[str, StrategySettings], username: str, password: str) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def _authorized(self) -> bool:
            return is_authorized(self.headers.get("Authorization"), username, password)

        def _require_auth(self) -> bool:
            if self._authorized():
                return True
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="autotrader"')
            self.send_header("Content-Length", "0")
            self.end_headers()
            return False

        def do_GET(self) -> None:
            try:
                self._do_GET()
            except Exception:
                logger.exception("unhandled error handling GET %s", self.path)
                self.send_error(500)

        def _do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/health":
                self._send_json(200, {"status": "ok"})
                return
            if not self._require_auth():
                return
            if parsed.path == "/":
                mode = "paper" if parse_qs(parsed.query).get("mode") == ["paper"] else "live"
                signal_strategies = [name for name, definition in STRATEGIES.items() if definition.records_signals]
                signals = {name: store.list_signals(name) for name in signal_strategies}
                gaps = {name: store.list_gaps(name) for name in signal_strategies}
                self._send_html(200, render_dashboard(config, store.list_positions(), signals, gaps, mode))
            elif parsed.path == "/api/map-fade":
                signals = store.list_signals(MapOneFadeStrategy.name)
                report = build_report(signals, store.list_gaps(MapOneFadeStrategy.name))
                self._send_json(200, {"report": report, "signals": signals})
            elif parsed.path == "/api/favorite-rebound":
                self._send_json(200, {"selected": config["favorite_rebound"].enabled,
                                      "live": config["favorite_rebound"].armed,
                                      "signals": store.list_signals("favorite_rebound")})
            elif parsed.path == "/api/map-break-quotes":
                self._send_json(200, {"live": config["map_break_quotes"].armed,
                                      "signals": store.list_signals("map_break_quotes")})
            elif parsed.path == "/api/positions":
                self._send_json(200, store.list_positions())
            else:
                self.send_error(404)

        def do_POST(self) -> None:
            self.send_error(405, "Dashboard is read-only")

        def _send_json(self, status: int, payload: object) -> None:
            body = json.dumps(payload, default=str).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_html(self, status: int, html_body: str) -> None:
            body = html_body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args) -> None:
            # Route the standard per-request access log through our own
            # logger (-> CloudWatch) instead of BaseHTTPRequestHandler's
            # default of writing straight to stderr with no timestamp/level.
            logger.info("%s - %s", self.address_string(), format % args)

    return Handler


def serve(store: Store, config: dict[str, StrategySettings], username: str, password: str, port: int) -> None:
    server = ThreadingHTTPServer(("0.0.0.0", port), build_handler(store, config, username, password))
    logger.info("autotrader web UI listening on port %d", port)
    server.serve_forever()
