import unittest
from app import parse_requirements, render
from infraq.catalog import CURRENCIES
from infraq.engine import assess
from infraq.optimizer import budget_plan


class BudgetTests(unittest.TestCase):
    def test_industry(self):
        default = assess(parse_requirements(""))
        cloud = assess(parse_requirements("industry=technology"))
        self.assertEqual(cloud["network"], 100)
        self.assertGreater(cloud["network"], default["network"])
        self.assertIn("Industry fit", cloud["scores"])
        self.assertAlmostEqual(sum(cloud["weights"].values()), 1)

    def test_weight_override(self):
        r = parse_requirements("weight_compute=100&weight_storage=0")
        a = assess(r)
        self.assertEqual(a["weights"]["Storage"], 0)
        self.assertGreater(a["weights"]["Compute"], .5)
        self.assertAlmostEqual(sum(a["weights"].values()), 1)
        self.assertIn("Best upgrades within budget", render(r))
        with self.assertRaises(ValueError):
            parse_requirements("weight_network=nan")

    def test_budget_limits(self):
        for currency, (_, rate) in CURRENCIES.items():
            r = parse_requirements(f"currency={currency}&budget={16000 * rate}")
            a = assess(r)
            choice = budget_plan(r, a)
            self.assertLessEqual(choice["cost"], 16000.01)
            self.assertGreater(choice["score"], a["score"])

    def test_no_budget(self):
        r = parse_requirements("budget=0")
        a = assess(r)
        self.assertEqual(budget_plan(r, a)["cost"], 0)
        new = parse_requirements("project=new&budget=0")
        self.assertIsNone(budget_plan(new, assess(new))["score"])

    def test_new_build(self):
        r = parse_requirements("project=new&budget=9999999&industry=finance")
        option = budget_plan(r, assess(r))
        self.assertTrue(option["actions"])
        self.assertLessEqual(option["cost"], r.budget)
