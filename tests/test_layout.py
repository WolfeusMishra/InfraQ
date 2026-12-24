import unittest
from dataclasses import replace
from infraq.designer import apply, seed
from infraq.engine import Requirements, assess
from infraq.layout import evaluate_layout
from infraq.report import report_pdf
from infraq.designer_view import render_designer


class LayoutTests(unittest.TestCase):
    def setUp(self):
        self.r = Requirements(project="new", budget=1000000)
        self.state = seed(2)

    def test_saved_capacity_and_backup(self):
        before = evaluate_layout(self.r, self.state)
        self.assertEqual(before["storage"], 0)
        self.state["devices"][3]["capacity_tb"] = 120
        after = evaluate_layout(self.r, self.state)
        self.assertGreater(after["score"], before["score"])
        self.assertGreater(after["estimate"], before["estimate"])
        apply(self.state, {"action": "delete_device", "device": self.state["devices"][4]["id"]})
        updated = evaluate_layout(self.r, self.state)
        self.assertFalse(updated["backup"])
        self.assertLess(updated["score"], after["score"])
        self.assertLess(updated["estimate"], after["estimate"])

    def test_independent_switches_and_speed(self):
        before = evaluate_layout(self.r, self.state)
        self.state["links"][0]["interface"] = "10GBASE-T"
        slow = evaluate_layout(self.r, self.state)
        self.assertLess(slow["scores"]["Networking"], before["scores"]["Networking"])
        self.state["links"].append(self.state["links"][0].copy())
        self.assertEqual(evaluate_layout(self.r, self.state)["scores"]["Networking"], slow["scores"]["Networking"])

    def test_pdf_and_view_share_assessment(self):
        self.state["devices"][0]["name"] = "Switch (A)"
        layout = evaluate_layout(self.r, self.state)
        page = render_designer(self.state, target={**layout, "currency": "USD", "query": "project=new"})
        self.assertIn("Download PDF", page)
        self.assertIn(str(layout["score"]), page)
        pdf = report_pdf(self.r, layout["target"], layout)
        self.assertTrue(pdf.startswith(b"%PDF-1.4"))
        self.assertIn(b"Connection matrix", pdf)
        self.assertIn(b"Switch \\(A\\)", pdf)
        self.assertIn(b"Floor 2", pdf)
        offset = int(pdf.split(b"startxref\n")[-1].splitlines()[0])
        self.assertEqual(pdf[offset:offset+4], b"xref")

    def test_upgrade_and_ai_reports(self):
        for r in (Requirements(), replace(self.r, workload="ai", ai="yes", currency="INR")):
            plan = assess(r)
            self.assertAlmostEqual(sum(plan["weights"].values()), 1)
            self.assertIn(b"Action checklist", report_pdf(r, plan))

    def test_device_capacity_validation(self):
        data = dict(action="add_device", floor=self.state["floors"][0]["id"],
                    rack=self.state["racks"][0]["id"], type="Server",
                    name="Node", u="1", units="2", capacity_tb="nan")
        with self.assertRaises(ValueError):
            apply(self.state, data)
        data["capacity_tb"] = "12.5"
        apply(self.state, data)
        self.assertEqual(self.state["devices"][-1]["capacity_tb"], 12.5)
