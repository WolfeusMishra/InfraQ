import unittest
from app import parse_requirements
from infraq.engine import assess
from infraq.storage import raid_layout, storage_plan, parse_drive_sizes


class StorageTests(unittest.TestCase):
    def test_raid_capacity_and_spares(self):
        for raid in ("RAID 0", "RAID 1", "RAID 5", "RAID 6", "RAID 10"):
            row = raid_layout(55, 7.68, raid)
            self.assertGreaterEqual(row["usable"], 55)
            self.assertEqual(row["active"] + row["spares"], row["total"])
            self.assertEqual(row["spares"], 0 if raid == "RAID 0" else row["groups"])
            if raid == "RAID 10":
                self.assertEqual(row["group_width"] % 2, 0)

    def test_recommendation_and_alternatives(self):
        plan = storage_plan(55, "1.92,7.68,12", "Auto", "database", False)
        self.assertEqual(plan["recommended"], "RAID 10")
        self.assertEqual(len(plan["alternatives"]), 3)

    def test_proposed_design_score_penalties(self):
        base = assess(parse_requirements("project=new&budget=999999999&rto=1000&rpo=4&offsite=yes&immutable=yes&restore_tested=yes&mfa=yes&segmentation=yes&encryption=yes&logging=yes&patching=yes"))
        worse = assess(parse_requirements("project=new&budget=999999999&raid=RAID+0&planned_hosts=1&uplink=10&redundant_network=no&planned_backup=no"))
        self.assertEqual(base["score"], 100)
        self.assertLess(worse["score"], base["score"])

    def test_invalid_sizes(self):
        for value in ("nan", "0", "abc", "1,"):
            with self.assertRaises(ValueError):
                parse_drive_sizes(value)
