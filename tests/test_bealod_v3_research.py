import unittest
from decimal import Decimal as D
from alodbebtc.bealod_performance import Outcome, summarize
from alodbebtc.bealod_academy import academy_report
from alodbebtc.bealod_event_research import event_candidates

class ResearchTests(unittest.TestCase):
    def test_empty_history(self):
        report = academy_report({}, 100)
        self.assertFalse(report["promotion_allowed"])
        self.assertFalse(report["real_orders_allowed"])
        self.assertEqual(report["ranked"], [])

    def test_cutoff(self):
        rows = [Outcome(str(i), i, D(".01")) for i in range(40)]
        self.assertEqual(summarize(rows, 30)["samples"], 30)
        self.assertTrue(summarize(rows, 30)["research_qualified"])

    def test_duplicates(self):
        row = Outcome("a", 1, D(".01"))
        with self.assertRaises(ValueError):
            summarize([row, row], 100)

    def test_drawdown(self):
        rows = [Outcome(str(i), i, D(".01")) for i in range(30)]
        rows.append(Outcome("loss", 31, D("-.20")))
        self.assertFalse(summarize(rows, 100)["research_qualified"])

    def test_event_missing_proof(self):
        self.assertFalse(any(event_candidates(migration_verified=True,
                                             migration_age_seconds=60).values()))

    def test_migration(self):
        result = event_candidates(migration_verified=True, migration_age_seconds=60,
                                  price_verified=True, sell_verified=True,
                                  holder_verified=True, liquidity_verified=True)
        self.assertTrue(result["migration_hunter"])
        self.assertFalse(result["whale_tracker"])

if __name__ == "__main__":
    unittest.main()
