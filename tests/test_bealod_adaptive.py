import unittest
from decimal import Decimal as D
from types import SimpleNamespace
from alodbebtc.bealod_strategy import PoolContext, evaluate
from alodbebtc.bealod_adaptive import evaluate_adaptive

class AdaptiveTests(unittest.TestCase):
    def setUp(self):
        self.now = 100000
        self.limits = dict(minimum_liquidity="20000", minimum_volume_5m="1000",
                           minimum_change_5m="5", maximum_change_5m="30",
                           minimum_buy_ratio="0.60")
        self.quote = SimpleNamespace(liquidity=D(50000), volume=D(3000),
                                     change=D(3), buy_ratio=D("0.70"))
        self.context = PoolContext(self.now-7200, D(13000), D(-5), 30)

    def decision(self):
        return evaluate_adaptive(self.quote, self.context, self.limits, self.now)

    def test_recovery(self):
        self.assertFalse(evaluate(self.quote, self.context, self.limits, self.now).eligible)
        self.assertTrue(self.decision().eligible)

    def test_low_liquidity(self):
        self.quote.liquidity = D(100)
        self.assertFalse(self.decision().eligible)

    def test_missing_data(self):
        self.quote.volume = None
        self.assertFalse(self.decision().eligible)

    def test_negative_momentum(self):
        self.quote.change = D(-3)
        self.assertFalse(self.decision().eligible)

    def test_new_pool(self):
        self.context = PoolContext(self.now-60, D(13000), D(5), 30)
        self.assertFalse(self.decision().eligible)

    def test_early_growth(self):
        self.context = PoolContext(self.now-7200, D(13000), D(5), 30)
        self.assertTrue(self.decision().eligible)

if __name__ == "__main__":
    unittest.main()
