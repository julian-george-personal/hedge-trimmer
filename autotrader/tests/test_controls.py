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

    def test_selecting_the_strategy_never_arms_it(self):
        config = configure(self.store, **self.updates(strategy="map_one_fade"))
        self.assertFalse(is_live_mode(config))
