import unittest
from urllib.parse import parse_qs
from app import assessment_query, parse_requirements, render
from infraq.engine import assess
from infraq.forecast import monthly_history, train


class ForecastTests(unittest.TestCase):
    def test_default_and_override(self):
        for query in ("", "growth="):
            self.assertEqual(assess(parse_requirements(query))["forecast"], 44)
        self.assertEqual(assess(parse_requirements("growth=0"))["forecast"], 40)

    def test_model_trains_on_monthly_history(self):
        history = "\n".join(f"{2020 + i//12}-{i%12+1:02d},{40+i}" for i in range(36))
        query = assessment_query({"history": history, "growth": "10"})
        self.assertNotIn("history", parse_qs(query))
        self.assertNotIn("2020-01", query)
        r = parse_requirements(query)
        self.assertEqual(r.data_tb, 75)
        self.assertEqual(assess(r)["forecast"], 87)
        self.assertIn("Linear regression selected", render(r, query=query))

    def test_baseline_wins(self):
        result = train([100 * 1.1**(i/12) for i in range(48)])
        self.assertFalse(result.used_model)
        self.assertEqual(result.growth, 10)

    def test_no_future_leakage(self):
        result = train([float(i) for i in range(1, 25)] + [500.0] * 12)
        self.assertGreater(result.error, 80)

    def test_reject_bad_history(self):
        for history in ("2022-01,20", "2020-01,nan", "2021-01,10\n2021-03,11",
                        "2021-01,10\n2021-01,11", "2021-01,-1"):
            with self.assertRaises(ValueError):
                monthly_history(history)
