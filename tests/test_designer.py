import tempfile
import unittest
from pathlib import Path

from infraq.designer import DesignStore, apply, seed


class DesignerTests(unittest.TestCase):
    def setUp(self):
        self.state = seed(2)
        self.floor = self.state["floors"][0]["id"]
        self.rack = self.state["racks"][0]["id"]

    def test_rack_collision(self):
        with self.assertRaisesRegex(ValueError, "occupied"):
            apply(self.state, {"action": "move_rack", "floor": self.floor,
                               "rack": self.rack, "x": "1", "y": "0"})

    def test_device_collision(self):
        with self.assertRaisesRegex(ValueError, "occupied"):
            apply(self.state, {"action": "add_device", "floor": self.floor,
                               "rack": self.rack, "name": "Server", "type": "Server",
                               "u": "40", "units": "2"})

    def test_move_between_floors_retains_connections(self):
        target = self.state["floors"][1]["id"]
        links = self.state["links"].copy()
        apply(self.state, {"action": "move_rack", "floor": self.floor, "rack": self.rack,
                           "destination": target, "x": "0", "y": "0"})
        self.assertEqual(self.state["racks"][0]["floor"], target)
        self.assertEqual(self.state["links"], links)

    def test_remove_device_removes_orphaned_connections(self):
        device = self.state["devices"][0]["id"]
        apply(self.state, {"action": "delete_device", "floor": self.floor,
                           "rack": self.rack, "device": device})
        self.assertFalse(any(device in (l["source"], l["target"]) for l in self.state["links"]))

    def test_persistence_and_rejected_update(self):
        with tempfile.TemporaryDirectory() as directory:
            store = DesignStore(Path(directory) / "design.json")
            original = store.read()
            store.change({"action": "add_floor", "name": "Recovery floor"})
            updated = store.read()
            self.assertEqual(len(updated["floors"]), len(original["floors"]) + 1)
            with self.assertRaises(ValueError):
                store.change({"action": "rename_floor", "floor": updated["floors"][0]["id"], "name": ""})
            self.assertEqual(store.read(), updated)


if __name__ == "__main__":
    unittest.main()
