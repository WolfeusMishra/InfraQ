import unittest

from app import parse_requirements, render
from infraq.catalog import connection_issue, money
from infraq.engine import assess


class IntakeTests(unittest.TestCase):
    def test_workloads_change_target(self):
        general = assess(parse_requirements("workload=general"))
        ai = assess(parse_requirements("workload=ai&cluster=yes&parameters_b=70"))
        self.assertGreater(ai["network"], general["network"])
        self.assertGreaterEqual(ai["gpu_nodes"], 2)
        self.assertIn("GPU capacity", ai["scores"])

    def test_new_build_excludes_existing_inventory(self):
        first = assess(parse_requirements("project=new&hosts=100&storage_tb=2000"))
        second = assess(parse_requirements("project=new&hosts=0&storage_tb=0"))
        self.assertEqual(first["estimate"], second["estimate"])
        self.assertIsInstance(first["score"], int)

    def test_route_link(self):
        self.assertIn("Open new-build designer", render(parse_requirements("project=new")))
        self.assertNotIn("Open new-build designer", render(parse_requirements("project=upgrade")))

    def test_currency_and_connection(self):
        self.assertEqual(money(100, "EUR"), "€94")
        self.assertEqual(money(100, "GBP"), "£78")
        self.assertEqual(money(100, "INR"), "₹9,285")
        self.assertTrue(connection_issue({"type": "UPS"}, {"type": "Server"}, "25G SFP28"))
        self.assertFalse(connection_issue({"type": "SAN switch"}, {"type": "Storage array"}, "16G FC"))
