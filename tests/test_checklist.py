import unittest
from dataclasses import replace
from app import parse_requirements, render
from infraq.designer import seed
from infraq.engine import Requirements, assess
from infraq.layout import evaluate_layout
from infraq.report import report_pdf


class ChecklistTests(unittest.TestCase):
    def test_inventory_changes_score_and_cost(self):
        normal = assess(Requirements(hosts=5))
        r = parse_requirements("hosts=5&existing_cores=16&existing_ram_gb=128")
        small = assess(r)
        self.assertLess(small["score"], normal["score"])
        self.assertGreater(small["estimate"], normal["estimate"])
        item = next(i for i in small["checklist"] if i["category"] == "Compute")
        self.assertEqual(item["cost"], small["missing_hosts"] * small["host_cost"])
        expected = assess(replace(r, added_hosts=small["missing_hosts"]))
        self.assertEqual(item["delta"], expected["score"] - small["score"])
        self.assertIn("16 cores", render(r))
        self.assertIn(b"16 cores", report_pdf(r, small))

    def test_new_build_has_no_duplicate_purchase_actions(self):
        plan = assess(Requirements(project="new", planned_hosts=2, planned_backup="no",
                                   uplink="10", redundant_network="no"))
        categories = [i["category"] for i in plan["checklist"]]
        self.assertEqual(len(set(categories)), len(categories))
        self.assertEqual(categories.count("Compute"), 1)
        self.assertEqual(categories.count("Networking"), 1)
        self.assertEqual(categories.count("Backup"), 1)
        self.assertNotIn("Storage", categories)
        self.assertNotIn("GPU capacity", categories)

    def test_layout_uses_declared_server_capacity(self):
        state = seed(1)
        r = Requirements(project="new")
        before = evaluate_layout(r, state)
        state["devices"][1].update(cores=8, ram_gb=64)
        after = evaluate_layout(r, state)
        self.assertLess(after["scores"]["Compute"], before["scores"]["Compute"])
        self.assertGreater(after["missing_hosts"], before["missing_hosts"])

    def test_unknown_cost_and_currency(self):
        r = Requirements(currency="GBP")
        a = assess(r)
        self.assertIn("Quote required", render(r))
        self.assertIn("£", render(r))
        self.assertIsNone(next(i["cost"] for i in a["checklist"] if i["category"] == "Security"))

    def test_backup_dependencies(self):
        result = assess(Requirements(backup=False))
        items = {item["category"]: item for item in result["checklist"]}
        self.assertEqual(items["Recovery"]["dependency"], "Requires backup first")
        self.assertIsNone(items["Restore testing"]["delta"])

    def test_profile_fallback_and_input_bounds(self):
        self.assertEqual(assess(parse_requirements(""))["installed_cores"], 32)
        with self.assertRaises(ValueError):
            parse_requirements("existing_ram_gb=-1")
