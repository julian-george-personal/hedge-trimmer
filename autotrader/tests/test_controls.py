from autotrader.storage.config import load_config
from autotrader.strategies.map_one_fade.strategy import is_live_mode
from autotrader.tests.fakes import configure
from autotrader.tests.harness import StrategyTestCase
from autotrader.web.server import _config_updates_from_fields


class ControlsTest(StrategyTestCase):
    def updates(self, **fields):
        return _config_updates_from_fields(load_config(self.store), fields)

    def test_live_flag_is_parsed_as_a_boolean(self):
        self.assertIs(self.updates(map_fade_live="off")["map_fade_live"], False)
        self.assertIs(self.updates(map_fade_live="on")["map_fade_live"], True)

    def test_unknown_strategy_is_ignored(self):
        self.assertNotIn("strategy", self.updates(strategy="nope"))

    def test_multiple_selections_and_legacy_migration(self):
        self.assertTrue(self.config.selects("map_one_fade"))
        updates = self.updates(strategy_controls="present", active_prematch="on", active_map_one_fade="on")
        config = self.config.with_updates(**updates)
        self.assertTrue(config.selects("prematch"))
        self.assertTrue(config.selects("map_one_fade"))
        self.assertEqual(self.updates(strategy_controls="present")["active_strategies"], [])

    def test_live_match_claim_is_exclusive(self):
        self.assertTrue(self.store.claim_live_event("match", "first"))
        self.assertFalse(self.store.claim_live_event("match", "second"))
        self.assertTrue(self.store.claim_live_event("another", "second"))

    def test_paper_collects_while_the_armed_trader_is_stopped(self):
        """The production setup: armed, stopped, pre-match selected."""
        self.config = self.config.with_updates(strategy="prematch", enabled=False, armed=True)
        self.assertTrue(self.strategy.wants_entries(self.config))
        self.finish_map_one()
        self.tick()
        self.assertEqual((self.record()["mode"], self.record()["status"]), ("paper", "resting"))
        self.assertEqual(self.client.create_calls, [])

    def test_live_needs_the_strategy_selected_and_started(self):
        ready = self.config.with_updates(armed=True, map_fade_live=True)
        self.assertTrue(is_live_mode(ready))
        self.assertFalse(is_live_mode(ready.with_updates(enabled=False)))
        self.assertFalse(is_live_mode(ready.with_updates(strategy="prematch")))

    def test_position_listings_return_only_positions(self):
        self.store.put_position("A", {"status": "open"})
        self.store.put_position("B", {"status": "closed"})
        self.store.put_market_scan("A", "2026-12-19T00:00:00", {"status": "open"})
        self.assertEqual([p["PK"] for p in self.store.list_open_positions()], ["POSITION#A"])
        self.assertEqual(len(self.store.list_positions()), 2)
        self.assertEqual(len(self.store.list_market_scans()), 1)

    def test_selecting_the_strategy_never_arms_it(self):
        config = configure(self.store, **self.updates(strategy="map_one_fade"))
        self.assertFalse(is_live_mode(config))
