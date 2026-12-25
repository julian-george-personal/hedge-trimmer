from autotrader.tests.harness import StrategyTestCase


class StorageTest(StrategyTestCase):
    def test_live_match_claim_is_exclusive(self):
        self.assertTrue(self.store.claim_live_event("match", "first"))
        self.assertFalse(self.store.claim_live_event("match", "second"))
        self.assertTrue(self.store.claim_live_event("another", "second"))

    def test_position_listings_return_only_positions(self):
        self.store.put_position("A", {"status": "open"})
        self.store.put_position("B", {"status": "closed"})
        self.store.put_market_scan("A", "2026-12-19T00:00:00", {"status": "open"})
        self.assertEqual([p["PK"] for p in self.store.list_open_positions()], ["POSITION#A"])
        self.assertEqual(len(self.store.list_positions()), 2)
        self.assertEqual(len(self.store.list_market_scans()), 1)
