"""Evaluate the saved physical layout against one workload assessment."""
from collections import Counter, defaultdict
from infraq.catalog import PROFILES, CURRENCIES
from infraq.engine import assess
from infraq.recovery import protection
from infraq.benchmarks import benchmark, weighted_score


def evaluate_layout(r, state):
    target = assess(r)
    devices = {d["id"]: d for d in state["devices"]}
    counts = Counter(d["type"] for d in devices.values())
    hosts = [d for d in devices.values() if d["type"] == "Server"]
    gpu = counts["GPU server"]
    switches = counts["Network switch"]
    links = defaultdict(dict)
    for link in state["links"]:
        interface = link["interface"]
        if interface == "Power" or interface.endswith(" FC"):
            continue
        for endpoint, peer in ((link["source"], link["target"]), (link["target"], link["source"])):
            if devices[peer]["type"] == "Network switch":
                speed = int(interface.split("G")[0])
                links[endpoint][peer] = max(speed, links[endpoint].get(peer, 0))

    def network_fit(device):
        speeds = sorted(links[device["id"]].values(), reverse=True)
        return sum(min(1, speed / target["network"]) for speed in speeds[:2]) / 2

    servers = hosts + [d for d in devices.values() if d["type"] == "GPU server"]
    network = sum(network_fit(d) for d in servers) / max(len(servers), 1)
    backup = any(d["type"] == "Backup appliance" and links[d["id"]] for d in devices.values())
    arrays = [d for d in devices.values() if d["type"] == "Storage array"]
    internal = r.storage_arch == "internal"
    storage = sum(d.get("capacity_tb", 0) for d in (hosts if internal else arrays))
    if internal:
        storage = min(storage, target["storage_design"]["selected"]["usable"])
    required = target["storage"]
    host_count = len(hosts)
    scores = dict(target["scores"])
    scores["Compute"] = min(100, round(100 * host_count / target["hosts"])) if target["vm_capacity"] else 0
    scores["Host resilience"] = 100 if host_count >= target["hosts"] else 40 if host_count > 1 else 0
    scores["Networking"] = round(100 * network)
    scores["Storage"] = round(min(1, storage / required) * target["storage_design"]["suitability"]) if required else 100
    scores["Data protection"] = 100 if backup else 0
    if "GPU capacity" in scores:
        scores["GPU capacity"] = min(100, round(100 * gpu / target["gpu_nodes"]))
    scores["Recovery readiness"] = protection(r, target["forecast"], backup)["recovery_score"]
    prices = {"Server": PROFILES["ai" if r.ai == "yes" else r.workload][2],
              "GPU server": 18000 + target["gpus_per_node"] * 25000,
              "Network switch": 6000, "SAN switch": 8000, "Firewall": 3500,
              "UPS": 2500, "Backup appliance": 4500 + target["recovery"]["repository"] * 90 * (2 if r.offsite == "yes" else 1)}
    estimate = sum(counts[k] * price for k, price in prices.items())
    pool = target["storage_design"]["selected"]
    estimate += storage * pool["cost"] / max(pool["usable"], 1)
    estimate += len(state["racks"]) * 1500 + len(state["links"]) * 150
    scores["Budget fit"] = min(100, round(100 * r.budget / CURRENCIES[r.currency][1] / max(estimate, 1)))
    weights = target["weights"]
    minimum_speed = min((max(links[d["id"]].values(), default=0) for d in servers), default=0)
    sector = benchmark(r, target["recovery"], minimum_speed, backup)
    if r.industry != "general":
        scores["Industry fit"] = sector["score"]
    score = weighted_score(scores, weights)
    gaps = []
    if len(state["floors"]) != r.floors:
        gaps.append(("Floors", f"Review {len(state['floors'])} configured floors against the requested {r.floors}."))
    if host_count < target["hosts"]:
        gaps.append(("Compute", f"Add {target['hosts'] - host_count} compute hosts for N+1 capacity."))
    if not target["vm_capacity"]:
        gaps.append(("Compute", "Select a larger host profile for the requested VM size."))
    if gpu < target["gpu_nodes"]:
        gaps.append(("GPU", f"Add {target['gpu_nodes'] - gpu} GPU nodes."))
    if storage < required:
        gaps.append(("Storage", f"Declare or add {required - storage:g} TB usable capacity on {'servers' if internal else 'storage arrays'}."))
    if switches < 2 or network < 1:
        gaps.append(("Network", f"Connect each server to two distinct switches at {target['network']} GbE or faster."))
    if not backup:
        gaps.append(("Backup", "Connect a backup appliance to a network switch."))
    if scores["Budget fit"] < 100:
        gaps.append(("Budget", "Review the layout cost against the available budget."))
    gaps.extend((category, action) for category, action in target["recommendations"]
                if category in ("Security", "Recovery", "RAID", "Internal storage"))
    if r.industry != "general":
        gaps.extend(("Industry benchmark", name) for name, passed in sector["checks"].items() if not passed)
    if not gaps:
        gaps.append(("Validation", "Test failover, throughput and recovery against the workload objectives."))
    return dict(benchmark=sector, score=score, scores=scores, estimate=round(estimate), recommendations=gaps,
                counts=counts, storage=storage, hosts=host_count, gpu=gpu, backup=backup,
                weights=weights, target=target, state=state)
