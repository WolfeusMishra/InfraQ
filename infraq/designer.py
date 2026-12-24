"""Persistent rack layout and connection editing for the local InfraQ workspace."""

import json
from pathlib import Path
from math import isfinite
from threading import RLock
from uuid import uuid4
from infraq.catalog import connection_issue

DEVICE_TYPES = {
    "Server": 2,
    "GPU server": 4,
    "Storage array": 4,
    "Network switch": 1,
    "SAN switch": 1,
    "Firewall": 1,
    "Backup appliance": 2,
    "UPS": 3,
}
INTERFACES = (
    "1GBASE-T", "10GBASE-T", "10G SFP+", "25G SFP28",
    "40G QSFP+", "100G QSFP28", "16G FC", "32G FC", "64G FC",
    "Power",
)
COLS, ROWS = 4, 3
LOCK = RLock()


def new_id():
    return uuid4().hex[:12]


def seed(floor_count):
    floors = [{"id": new_id(), "name": f"Floor {i + 1}"} for i in range(floor_count)]
    rack_a = {"id": new_id(), "floor": floors[0]["id"], "name": "Rack A01", "x": 0, "y": 0, "units": 42}
    rack_b = {"id": new_id(), "floor": floors[0]["id"], "name": "Rack A02", "x": 1, "y": 0, "units": 42}
    devices = [
        {"id": new_id(), "rack": rack_a["id"], "name": "Core switch 01", "type": "Network switch", "u": 42, "units": 1},
        {"id": new_id(), "rack": rack_a["id"], "name": "Compute 01", "type": "Server", "u": 40, "units": 2},
        {"id": new_id(), "rack": rack_a["id"], "name": "Compute 02", "type": "Server", "u": 38, "units": 2},
        {"id": new_id(), "rack": rack_b["id"], "name": "Storage 01", "type": "Storage array", "u": 39, "units": 4},
        {"id": new_id(), "rack": rack_b["id"], "name": "Backup 01", "type": "Backup appliance", "u": 37, "units": 2},
    ]
    links = [
        {"id": new_id(), "source": devices[0]["id"], "target": d["id"], "interface": "25G SFP28"}
        for d in devices[1:]
    ]
    return {"floors": floors, "racks": [rack_a, rack_b], "devices": devices, "links": links}


def find(items, key, kind):
    item = next((item for item in items if item["id"] == key), None)
    if item is None:
        raise ValueError(f"Select a valid {kind}.")
    return item


def number(data, key, low, high):
    try:
        value = int(data.get(key, ""))
    except ValueError:
        raise ValueError(f"Enter a whole number for {key}.") from None
    if not low <= value <= high:
        raise ValueError(f"{key} must be between {low} and {high}.")
    return value


def name(data):
    value = data.get("name", "").strip()
    if not value or len(value) > 60:
        raise ValueError("Enter a name from 1 to 60 characters.")
    return value


def check_position(state, floor, x, y, except_id=None):
    if any(r["floor"] == floor and r["x"] == x and r["y"] == y and r["id"] != except_id for r in state["racks"]):
        raise ValueError("That floor position is already occupied.")


def check_units(state, rack, start, units, except_id=None):
    if start + units - 1 > rack["units"]:
        raise ValueError("The device extends above the rack.")
    for device in state["devices"]:
        if device["rack"] == rack["id"] and device["id"] != except_id:
            if start < device["u"] + device["units"] and device["u"] < start + units:
                raise ValueError("Those rack units are already occupied.")


def apply(state, data):
    action = data.get("action")
    floor_id = data.get("floor")
    rack_id = data.get("rack")
    if action == "add_floor":
        if len(state["floors"]) >= 100:
            raise ValueError("A maximum of 100 floors is supported.")
        floor_id = new_id()
        state["floors"].append({"id": floor_id, "name": name(data)})
        rack_id = ""
    elif action == "rename_floor":
        find(state["floors"], floor_id, "floor")["name"] = name(data)
    elif action == "delete_floor":
        floor = find(state["floors"], floor_id, "floor")
        if len(state["floors"]) == 1 or any(r["floor"] == floor_id for r in state["racks"]):
            raise ValueError("A floor must be empty, and at least one floor is required.")
        state["floors"].remove(floor)
        floor_id, rack_id = state["floors"][0]["id"], ""
    elif action in ("add_rack", "edit_rack", "move_rack"):
        floor = find(state["floors"], data.get("destination", floor_id), "floor")
        x, y = number(data, "x", 0, COLS - 1), number(data, "y", 0, ROWS - 1)
        rack = find(state["racks"], rack_id, "rack") if action != "add_rack" else None
        check_position(state, floor["id"], x, y, rack_id if rack else None)
        if action == "add_rack":
            rack_id = new_id()
            state["racks"].append({"id": rack_id, "name": name(data), "floor": floor["id"], "x": x, "y": y, "units": number(data, "units", 6, 52)})
        elif action == "edit_rack":
            units = number(data, "units", 6, 52)
            if any(d["rack"] == rack_id and d["u"] + d["units"] - 1 > units for d in state["devices"]):
                raise ValueError("The reduced rack height would exclude existing equipment.")
            rack.update(name=name(data), units=units, floor=floor["id"], x=x, y=y)
        else:
            rack.update(floor=floor["id"], x=x, y=y)
        floor_id = floor["id"]
    elif action == "delete_rack":
        rack = find(state["racks"], rack_id, "rack")
        if any(d["rack"] == rack_id for d in state["devices"]):
            raise ValueError("Remove or move equipment before deleting this rack.")
        state["racks"].remove(rack)
        rack_id = ""
    elif action in ("add_device", "edit_device"):
        rack = find(state["racks"], data.get("destination", rack_id), "rack")
        kind = data.get("type")
        if kind not in DEVICE_TYPES:
            raise ValueError("Choose an equipment type.")
        units, start = number(data, "units", 1, rack["units"]), number(data, "u", 1, rack["units"])
        device = find(state["devices"], data.get("device"), "device") if action == "edit_device" else None
        check_units(state, rack, start, units, device["id"] if device else None)
        details = {"name": name(data), "type": kind, "rack": rack["id"], "u": start, "units": units}
        if kind in ("Server", "Storage array"):
            try:
                capacity = float(data.get("capacity_tb", 0))
            except ValueError:
                raise ValueError("Enter usable storage in TB.") from None
            if not isfinite(capacity) or not 0 <= capacity <= 10000000:
                raise ValueError("Usable storage must be between 0 and 10 million TB.")
            details["capacity_tb"] = capacity
        if kind == "Server":
            for key, maximum in (("cores", 1024), ("ram_gb", 65536)):
                details[key] = number(data, key, 0, maximum) if key in data else 0
        if device:
            for link in state["links"]:
                if device["id"] in (link["source"], link["target"]):
                    peer_id = link["source"] if link["target"] == device["id"] else link["target"]
                    issue = connection_issue(details, find(state["devices"], peer_id, "device"), link["interface"])
                    if issue:
                        raise ValueError(issue)
            for key in ("capacity_tb", "cores", "ram_gb"):
                device.pop(key, None)
            device.update(details)
        else:
            state["devices"].append({"id": new_id(), **details})
        floor_id, rack_id = rack["floor"], rack["id"]
    elif action == "delete_device":
        device = find(state["devices"], data.get("device"), "device")
        state["devices"].remove(device)
        state["links"] = [l for l in state["links"] if device["id"] not in (l["source"], l["target"])]
    elif action in ("add_link", "edit_link"):
        source = find(state["devices"], data.get("source"), "source device")
        target = find(state["devices"], data.get("target"), "target device")
        interface = data.get("interface")
        if source == target or interface not in INTERFACES:
            raise ValueError("Choose two distinct devices and a supported interface.")
        issue = connection_issue(source, target, interface)
        if issue:
            raise ValueError(issue)
        link = find(state["links"], data.get("link"), "connection") if action == "edit_link" else None
        details = {"source": source["id"], "target": target["id"], "interface": interface}
        if link:
            link.update(details)
        else:
            state["links"].append({"id": new_id(), **details})
    elif action == "delete_link":
        state["links"].remove(find(state["links"], data.get("link"), "connection"))
    else:
        raise ValueError("Unknown designer action.")
    return floor_id, rack_id


class DesignStore:
    def __init__(self, path, blank=False):
        self.path = Path(path)
        self.blank = blank

    def _save(self, state):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(state, indent=2), encoding="utf-8")
        temporary.replace(self.path)

    def read(self, floors=1):
        with LOCK:
            if not self.path.exists():
                state = seed(floors)
                if self.blank:
                    state.update(racks=[], devices=[], links=[])
                self._save(state)
            return json.loads(self.path.read_text(encoding="utf-8"))

    def change(self, data):
        with LOCK:
            state = self.read()
            floor, rack = apply(state, data)
            self._save(state)
            return state, floor, rack
