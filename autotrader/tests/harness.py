import unittest

from autotrader.storage.config import MapFadeSettings
from autotrader.orders.timeutil import to_iso
from autotrader.strategies.map_one_fade.feed import KalshiLiveDataFeed
from autotrader.strategies.map_one_fade.strategy import MapOneFadeStrategy
from autotrader.tests.fakes import EVENT, Clock, FakeKalshi, live_data, make_store


class StrategyTestCase(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.client = FakeKalshi(self.clock)
        self.store = make_store()
        self.config = MapFadeSettings(mode="paper", bet_per_match_dollars=5)
        self.strategy = self.new_strategy()

    def new_strategy(self):
        """A fresh instance is what a process restart looks like."""
        feed = KalshiLiveDataFeed(self.client, self.clock)
        return MapOneFadeStrategy(self.client, self.store, feed, "KXCS2GAME", self.clock)

    def tick(self, seconds=5):
        self.clock.advance(seconds)
        self.strategy.discover(self.config, run_scan=False)
        self.strategy.manage(self.config)

    def finish_map_one(self, **changes):
        self.client.live["milestone-1"] = live_data(to_iso(self.clock()), **changes)

    def record(self):
        records = self.store.list_signals("map_one_fade")
        self.assertLessEqual(len(records), 1)
        return records[0] if records else None

    def gap_reasons(self):
        return {gap["reason"] for gap in self.store.list_gaps("map_one_fade") if gap["event_ticker"] == EVENT}
