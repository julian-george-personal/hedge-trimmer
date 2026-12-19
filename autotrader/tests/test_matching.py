from autotrader.tests.fakes import TEAM_A, TEAM_B, TICKER_A, TICKER_B, MAP_EVENT, live_data, market, milestone
from autotrader.tests.harness import StrategyTestCase


class TeamAndMarketMatchingTest(StrategyTestCase):
    def test_orders_the_map_one_loser(self):
        self.finish_map_one(home_won=True)
        self.tick()
        self.assertEqual(self.record()["ticker"], TICKER_B)
        self.assertEqual(self.record()["loser_competitor_id"], TEAM_B)

    def test_away_win_fades_the_home_team(self):
        self.finish_map_one(home_won=False)
        self.tick()
        self.assertEqual(self.record()["ticker"], TICKER_A)

    def test_markets_that_do_not_match_the_competitors_are_ambiguous(self):
        self.client.markets[TICKER_B] = market(TICKER_B, "someone-else", "Charlie")
        self.finish_map_one()
        self.tick()
        self.tick(120)
        self.assertEqual(self.record()["miss_reason"], "ambiguous_market_match")

    def test_disagreeing_map_market_blocks_the_order(self):
        self.client.map_markets = [market(MAP_EVENT + "-BBB", TEAM_B, "Bravo", result="yes")]
        self.finish_map_one(home_won=True)
        self.tick()
        self.assertNotIn("yes_price_cents", self.record())

    def test_unusable_results_are_recorded_as_missing_data_not_traded(self):
        cases = {
            "live_data_delayed": {"live_data_delayed": True},
            "live_data_format_mismatch": {"format": "BO1"},
            "ambiguous_map_winner": {"home_periods": {"period_1": 3}},
            "result_first_seen_after_map_two": {"home_score": 1, "away_score": 1},
        }
        for reason, changes in cases.items():
            with self.subTest(reason):
                self.setUp()
                self.client.live["milestone-1"] = live_data(self.clock().isoformat(), **changes)
                self.tick()
                self.assertIsNone(self.record())
                self.assertIn(reason, self.gap_reasons())

    def test_missing_format_and_round_scores_are_accepted(self):
        self.finish_map_one(format=None, home_periods=None, away_periods=None)
        self.tick()
        self.assertEqual(self.record()["ticker"], TICKER_B)

    def test_two_milestones_for_one_event_are_ambiguous(self):
        self.client.milestones = [milestone(), milestone()]
        self.finish_map_one()
        self.tick()
        self.assertIsNone(self.record())
        self.assertIn("ambiguous_milestone", self.gap_reasons())

    def test_best_of_one_is_ignored(self):
        self.client.milestones = [milestone(num_periods=1)]
        self.finish_map_one()
        self.tick()
        self.assertIsNone(self.record())
        self.assertEqual(self.gap_reasons(), set())
