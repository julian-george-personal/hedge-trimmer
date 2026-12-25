import base64
import json
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

from autotrader.configuration import CONFIG_PATH, load_config
from autotrader.tests.fakes import make_store
from autotrader.web.server import build_handler


class ConfigurationTest(unittest.TestCase):
    def test_invalid_settings_fail_loading(self):
        invalid = {"mode": "activate", "move_cents": True, "min_spread_cents": 11, "unknown": 1}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "strategy_config.json"
            for key, value in invalid.items():
                with self.subTest(key=key):
                    document = json.loads(CONFIG_PATH.read_text())
                    document["strategies"]["favorite_rebound"][key] = value
                    path.write_text(json.dumps(document))
                    with self.assertRaisesRegex(ValueError, "favorite_rebound"):
                        load_config(path)


class DashboardTest(unittest.TestCase):
    def test_history_defaults_to_live_and_post_cannot_change_config(self):
        config = load_config()
        store = make_store()
        for mode in ("live", "paper"):
            store.create_signal({
                "strategy": "favorite_rebound", "event_ticker": f"{mode}-match-marker",
                "signal_at": 1797696000, "mode": mode, "status": "resting", "yes_price_cents": 55,
            })

        handler = build_handler(store, config, "test", "secret")
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
            thread.start()
            client = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            headers = {"Authorization": "Basic " + base64.b64encode(b"test:secret").decode()}
            try:
                client.request("GET", "/", headers=headers)
                response = client.getresponse()
                self.assertEqual(response.status, 200)
                page = response.read().decode()
                self.assertIn("live-match-marker", page)
                self.assertNotIn("paper-match-marker", page)
                self.assertIn("Active strategies", page)
                self.assertNotIn('method="post"', page)

                client.request("GET", "/?mode=paper", headers=headers)
                response = client.getresponse()
                self.assertEqual(response.status, 200)
                page = response.read().decode()
                self.assertIn("paper-match-marker", page)
                self.assertNotIn("live-match-marker", page)

                for path in ("/config", "/control"):
                    client.request("POST", path, body="action=stop", headers=headers)
                    response = client.getresponse()
                    self.assertEqual(response.status, 405)
                    response.read()
            finally:
                client.close()
                server.shutdown()
                thread.join()
