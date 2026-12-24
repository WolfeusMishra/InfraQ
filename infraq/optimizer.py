"""Compare complete upgrade packages under a single spending cap."""
from dataclasses import replace
from itertools import product

from infraq.catalog import CURRENCIES, PROFILES
from infraq.engine import assess


def budget_plan(r, baseline):
    limit = r.budget / CURRENCIES[r.currency][1]
    if r.project == "new":
        # Keep the workload, selected media, RAID and protection requirements.
        # Right-size excess hosts and compare the requested and workload-sized pools.
        options = []
        for mode in dict.fromkeys((r.capacity_mode, "auto")):
            candidate = replace(r, capacity_mode=mode, planned_hosts=baseline["hosts"],
                                planned_gpu_nodes=baseline["gpu_nodes"], planned_backup="yes",
                                redundant_network="yes", uplink="Auto")
            try:
                result = assess(candidate)
            except ValueError:
                continue
            if result["unplaced_vms"] or result["storage_design"]["selected"]["usable"] < result["storage"]:
                continue
            pool = result["storage_design"]["selected"]
            if r.capacity_mode in ("raw", "usable") and pool[r.capacity_mode] < r.capacity_target:
                continue
            actions = [f"{result['hosts']} compute hosts and {result['gpu_nodes']} GPU nodes",
                       f"{pool['total']} drives, {pool['usable']:g} TB usable",
                       f"Dual {result['network']} GbE uplinks and a backup repository"]
            options.append((result["score"], result["estimate"], actions))
        feasible = [option for option in options if option[1] <= limit]
        if not feasible:
            return {"actions": [], "score": None, "cost": min((item[1] for item in options), default=None)}
        score, cost, actions = max(feasible, key=lambda item: (item[0], -item[1]))
        return {"actions": actions, "score": score, "cost": cost}

    # Each package is a complete gap closure. Evaluate all combinations, including
    # the option to spend nothing. Re-score each combination with the same weights.
    parts = []
    host_price = PROFILES["ai" if r.ai == "yes" else r.workload][2]
    missing = baseline["hosts"] - r.hosts

    gap = baseline["storage"] - r.storage_tb
    if gap > 0:
        parts.append((f"Add {gap:g} TB usable storage", gap * 180, {"storage_tb": baseline["storage"]}))
    if r.network_gbps < baseline["network"]:
        parts.append((f"Upgrade uplinks to {baseline['network']} GbE", 6000, {"network_gbps": baseline["network"]}))
    if not r.backup:
        price = 4500 + baseline["recovery"]["repository"] * 90 * (2 if r.offsite == "yes" else 1)
        parts.append(("Add a backup repository", price, {"backup": True}))
    if baseline["gpu_add"]:
        count = baseline["gpu_add"]
        price = count * (18000 + baseline["gpus_per_node"] * 25000)
        parts.append((f"Provision {count} GPU nodes", price,
                      {"existing_gpu_nodes": baseline["gpu_nodes"],
                       "existing_gpus_per_node": baseline["gpus_per_node"],
                       "existing_gpu_memory": int(r.gpu_memory)}))
    best = {"score": baseline["score"], "cost": 0, "actions": []}
    for mask in product((False, True), repeat=len(parts)):
        chosen = [part for enabled, part in zip(mask, parts) if enabled]
        cost = sum(part[1] for part in chosen)
        if cost > limit:
            continue
        changes = {k: v for part in chosen for k, v in part[2].items()}
        affordable = min(max(0, missing), int((limit - cost) // host_price)) if baseline["vm_capacity"] else 0
        # Host coverage grows monotonically. Also check the first redundant
        # pair and the smallest count that earns the same rounded score.
        def projected(count):
            return assess(replace(r, hosts=r.hosts + count, **changes))["score"]

        score = projected(affordable)
        if score <= best["score"] and (score != best["score"] or cost >= best["cost"]):
            continue
        low, high = 0, affordable
        while low < high:
            middle = (low + high) // 2
            if projected(middle) == score:
                high = middle
            else:
                low = middle + 1
        cost += low * host_price
        if (score, -cost) > (best["score"], -best["cost"]):
            actions = [part[0] for part in chosen]
            if low:
                actions.insert(0, f"Add {low} compute host(s)")
            best = {"score": score, "cost": cost, "actions": actions}
    return best
