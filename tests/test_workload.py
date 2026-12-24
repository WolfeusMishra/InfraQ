import unittest
from datetime import datetime, timedelta
from app import assessment_query, parse_requirements, render
from infraq.engine import assess
from infraq.report import report_pdf
from infraq.workload import HEADER, parse_usage, train_usage


def series(cpu=20, ram=100, gpu=0, vram=0):
    start = datetime(2026, 1, 1)
    lines = [HEADER]
    for hour in range(96):
        stamp = (start + timedelta(hours=hour)).isoformat(timespec="minutes")
        lines.append(f"{stamp},{cpu + hour % 24},{ram},{gpu},{vram}")
    return "\n".join(lines)


class UsageTests(unittest.TestCase):
    def test_summary_and_sizing(self):
        query = assessment_query({"project": "new", "telemetry": series(180, 1200, 5, 160)})
        self.assertNotIn("2026-01", query)
        self.assertNotIn("telemetry", query)
        r = parse_requirements(query)
        a = assess(r)
        self.assertGreaterEqual((a["hosts"] - 1) * a["cores"] * .75, 203)
        self.assertGreaterEqual((a["hosts"] - 1) * a["ram"] * .75, 1200)
        self.assertGreaterEqual(a["gpu_nodes"] * a["gpus_per_node"] * .8, 5)
        self.assertIn("Server sizing from measured usage", render(r, query=query))
        self.assertIn(b"Measured resource demand", report_pdf(r, a))

    def test_chronological_model_and_baseline(self):
        rows = [(i * 1.0, 200, 0, 0) for i in range(96)]
        cpu, memory, *_ = train_usage(rows)
        self.assertEqual(cpu[4], 1)
        self.assertGreater(cpu[1], cpu[0])
        self.assertEqual(memory[4], 0)
        self.assertEqual(memory[1], 200)

    def test_invalid_data(self):
        for data in (series().replace("T01:00", "T02:00"), series(ram=-1), series(cpu=float("nan")), "bad"):
            with self.assertRaises(ValueError):
                parse_usage(data)
        with self.assertRaises(ValueError):
            parse_requirements("usage=1,2,3")

    def test_cpu_only(self):
        r = parse_requirements(assessment_query({"telemetry": series()}))
        self.assertEqual(assess(r)["gpu_nodes"], 0)
