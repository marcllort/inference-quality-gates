import unittest
from report import binomial_upper, paired, scenario_loss


class Statistics(unittest.TestCase):
    def test_exact_bound(self):
        for n in (48, 149, 300):
            self.assertAlmostEqual(binomial_upper(0, n, 0.95), 1 - 0.05 ** (1 / n))
        self.assertAlmostEqual(binomial_upper(48, 48, 0.95), 1)
        self.assertGreater(binomial_upper(1, 48, 0.95), binomial_upper(0, 48, 0.95))

    def test_discordance(self):
        x = [{"exact": False}] * 6
        y = [{"exact": True}] * 6
        self.assertEqual(paired(x, y)["mcnemar_p"], 0.03125)
        self.assertEqual(paired(y, x)["delta_pp"], -100)
        self.assertEqual(paired(x, x)["mcnemar_p"], 1)

    def test_review_not_double_charged(self):
        row = {
            "truth": "page",
            "predicted": "scale",
            "exact": False,
            "valid_contract": False,
        }
        prices = dict(miss_page=25, review_invalid=0.65, false_scale=8)
        self.assertEqual(scenario_loss(row, prices), 0.65)
        self.assertEqual(scenario_loss(dict(row, valid_contract=True), prices), 25)
