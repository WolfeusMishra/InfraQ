import unittest
from app import parse_requirements, render
from infraq.engine import assess


class ExtendedStorageTests(unittest.TestCase):
    def test_usable_and_raw_modes(self):
        for mode, key in (("raw", "raw"), ("usable", "usable")):
            r = parse_requirements(f"project=new&storage_arch=nvme&capacity_mode={mode}&capacity_target=100")
            plan = assess(r)["storage_design"]
            self.assertGreaterEqual(plan["selected"][key], 100)
            self.assertEqual(plan["pools"][0]["media"], "nvme")
            self.assertIn("Proposed:", render(r))

    def test_raw_request_below_workload_gets_recommended_configuration(self):
        r = parse_requirements("project=new&storage_arch=hybrid&capacity_mode=raw&capacity_target=100")
        result = assess(r)
        self.assertLess(result["storage_design"]["selected"]["usable"], result["storage"])
        self.assertGreaterEqual(result["workload_storage"]["selected"]["usable"], result["storage"])
        self.assertIn("Workload-capacity recommendation", render(r))

    def test_hybrid_keeps_independent_pools(self):
        plan = assess(parse_requirements("project=new&storage_arch=hybrid&drive_media=sas_ssd&capacity_mode=usable&capacity_target=100"))["storage_design"]
        self.assertEqual([p["media"] for p in plan["pools"]], ["sas_ssd", "nl_sas"])
        self.assertGreaterEqual(plan["selected"]["usable"], 100)
        self.assertEqual(plan["pools"][1]["raid"], "RAID 6")

    def test_invalid_combinations(self):
        for query in [
            "storage_arch=hybrid&drive_media=nvme",
            "storage_arch=nvme&drive_media=nl_sas",
            "capacity_mode=drives&drive_media=nl_sas&drive_sizes=7.68",
        ]:
            with self.assertRaises(ValueError):
                assess(parse_requirements(query))

    def test_internal_bay_constraint(self):
        r = parse_requirements("project=new&storage_arch=internal&drive_media=sata_hdd&capacity_mode=drives&drive_sizes=12,16&drive_bays=12")
        pool = assess(r)["storage_design"]["pools"][0]
        self.assertLessEqual(pool["per_host"], 12)
        with self.assertRaises(ValueError):
            assess(parse_requirements("project=new&storage_arch=internal&drive_bays=1"))

    def test_recovery_readiness(self):
        r = parse_requirements("project=new&rto=1&rpo=1&backup_interval=4&restore_mbps=1000&offsite=no")
        result = assess(r)["recovery"]
        self.assertFalse(result["recovery_checks"]["Backup interval meets RPO"])
        self.assertFalse(result["recovery_checks"]["Estimated full restore meets RTO"])
        self.assertGreater(result["repository"], r.data_tb)
