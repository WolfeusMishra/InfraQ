"""One finding per gap, with independent, counterfactual score projections."""
from dataclasses import replace
from math import ceil

from infraq.benchmarks import INDUSTRIES, weighted_score
from infraq.catalog import CURRENCIES, money
from infraq.recovery import protection


def build_checklist(r, plan, evaluate, layout=None):
    current = layout or plan
    new = r.project == "new"
    items = []
    backup = layout["backup"] if layout else plan["configured_backup"] if new else r.backup
    hosts = layout["hosts"] if layout else plan["configured_hosts"] if new else r.hosts
    gpu = layout["gpu"] if layout else plan["configured_gpu"] if new else r.existing_gpu_nodes
    pool = plan["storage_design"]["selected"]
    storage = layout["storage"] if layout else pool["usable"] if new else r.storage_tb
    network = layout["minimum_speed"] if layout else plan["proposed_network"] if new else r.network_gbps

    def add(category, actual, target, action, cost=None, changes=None, revised=None):
        projected = None
        if changes:
            try:
                updated = evaluate(replace(r, **changes))
                projected = updated["score"]
                if new and cost is None:
                    cost = max(0, updated["estimate"] - plan["estimate"])
            except ValueError:
                # A hardware limit may prevent the proposed change.
                action += " Recheck the hardware constraints before pricing."
        if revised:
            scores = {**current["scores"], **revised}
            if cost is not None:
                spend = current["estimate"] + cost
                scores["Budget fit"] = min(100, round(100 * r.budget / CURRENCIES[r.currency][1] / max(1, spend)))
            projected = weighted_score(scores, current["weights"])
        items.append(dict(category=category, current=actual, target=target, action=action,
                          cost=cost, delta=None if projected is None else projected-current["score"]))

    if layout and len(layout["state"]["floors"]) != r.floors:
        add("Floors", str(len(layout["state"]["floors"])), str(r.floors), "Align the floor plan with the site requirements.")
    spec = f"{plan['cores']} cores / {plan['ram']} GB RAM"
    if not plan["vm_capacity"]:
        add("Compute", f"{r.vcpu} vCPU / {r.ram_gb} GB per VM", spec, "Select a larger host that can fit the VM.")
    else:
        missing = layout["missing_hosts"] if layout else max(0, plan["hosts"] - hosts) if new else plan["missing_hosts"]
        if missing:
            actual = f"{hosts} hosts"
            if not new:
                actual += f" × {plan['installed_cores']} cores / {plan['installed_ram']} GB · {plan['equivalents']:.2f} reference hosts"
                if not r.existing_cores or not r.existing_ram_gb:
                    actual += " (profile assumed for missing specifications)"
            if layout:
                actual += f" · {layout['equivalents']:.2f} reference hosts"
            add("Compute", actual, f"{plan['hosts']} reference hosts × {spec} including spare",
                f"Add {missing} hosts with {spec} each.", missing * plan["host_cost"],
                None if layout else {"planned_hosts": plan["hosts"]} if new else {"added_hosts": r.added_hosts + missing},
                {"Compute": 100, "Host resilience": 100} if layout else None)
    if plan["gpu_nodes"]:
        missing = max(0, plan["gpu_nodes"] - gpu) if new else plan["gpu_add"]
        if missing:
            change = {"planned_gpu_nodes": plan["gpu_nodes"]} if new else {
                "existing_gpu_nodes": plan["gpu_nodes"], "existing_gpus_per_node": plan["gpus_per_node"],
                "existing_gpu_memory": int(r.gpu_memory)}
            add("GPU capacity", f"{gpu} nodes", f"{plan['gpu_nodes']} nodes × {plan['gpus_per_node']} GPUs",
                f"Provision {missing} nodes with {r.gpu_memory} GB per GPU.",
                missing * (18000 + plan["gpus_per_node"] * 25000), None if layout else change,
                {"GPU capacity": 100} if layout else None)
    if storage < plan["storage"]:
        gap = plan["storage"] - storage
        cost = gap * 180 if not new else None
        if layout:
            cost = gap * pool["cost"] / max(1, pool["usable"])
        change = {"capacity_mode": "auto"} if new else {"storage_tb": plan["storage"]}
        add("Storage", f"{storage:g} TB usable", f"{plan['storage']:g} TB usable",
            f"Provide at least {gap:g} TB more usable capacity.",
            cost, None if layout else change,
            {"Storage": plan["storage_design"]["suitability"]} if layout else None)
    if plan["storage_design"]["suitability"] < 100:
        raid = plan["storage_design"]["recommended"]
        add("RAID", pool["raid"], raid, f"Review {raid} and media suitability for the workload.",
            changes={"raid": raid} if new and not layout else None)
    if r.storage_arch == "internal":
        add("Replication", "Server-local storage", "Host failover", "Validate cross-host replication and failover.")
    if network < plan["network"] or (new and (current["scores"]["Networking"] < 100)):
        actual = f"{network} GbE"
        if new:
            actual += f" · {current['scores']['Networking']}% network coverage"
        add("Networking", actual, f"Dual {plan['network']} GbE uplinks",
            "Connect hosts to independent switches at the target speed.",
            6000 if not new else None,
            None if layout else {"uplink": "Auto", "redundant_network": "yes"} if new else {"network_gbps": plan["network"]},
            {"Networking": 100} if layout else None)

    recovery = protection(r, plan["forecast"], backup)
    if not backup:
        cost = 4500 + recovery["repository"] * 90 * (2 if r.offsite == "yes" else 1)
        add("Backup", "No connected repository" if layout else "Absent", f"{recovery['repository']:g} TB repository",
            "Provide an isolated backup repository and connect it to the backup network.", cost,
            None if layout else {"planned_backup": "yes"} if new else {"backup": True},
            {"Data protection": 100, "Recovery readiness": protection(r, plan["forecast"], True)["recovery_score"]} if layout else None)
    _, sector_rto, sector_rpo, _, _ = INDUSTRIES[r.industry]
    rto, rpo = r.rto, r.rpo
    if r.industry != "general":
        rto, rpo = min(rto, sector_rto), min(rpo, sector_rpo)
    if r.backup_interval > rpo or recovery["restore_hours"] > rto:
        required = ceil(plan["forecast"] * 8000000 / (rto * 3600))
        change = {"backup_interval": min(rpo, r.backup_interval), "restore_mbps": max(required, r.restore_mbps)}
        add("Recovery", f"{r.backup_interval:g} h interval / {recovery['restore_hours']:g} h transfer",
            f"Interval ≤ {rpo:g} h / restore ≤ {rto:g} h",
            f"Schedule backups at least every {rpo:g} h and test ≥ {required:,} Mbps effective restore throughput.",
            changes=change if not layout else None)
    if r.offsite != "yes" or r.immutable != "yes":
        add("Backup isolation", f"Offsite {r.offsite} / immutable {r.immutable}", "Offsite and immutable or offline",
            "Maintain an isolated recovery copy.", changes={"offsite": "yes", "immutable": "yes"} if not layout else None)
    if r.restore_tested != "yes":
        add("Restore testing", "Unverified", "Tested recovery", "Run a restore exercise and record the result.",
            changes={"restore_tested": "yes"} if not layout else None)
    missing = [name for name, passed in recovery["security"].items() if not passed]
    if missing:
        add("Security", f"{5-len(missing)}/5 controls", "5/5 controls", "Implement or verify " + ", ".join(missing) + ".",
            changes={key: "yes" for key in ("mfa", "segmentation", "encryption", "logging", "patching")} if not layout else None,
            revised={"Security controls": 100} if layout else None)
    if not backup:
        for item in items:
            if item["category"] in ("Recovery", "Backup isolation", "Restore testing"):
                item["delta"] = None
                item["dependency"] = "Requires backup first"
    if current["estimate"] * CURRENCIES[r.currency][1] > r.budget:
        add("Budget", money(current["estimate"], r.currency), f"{r.currency} {r.budget:,.0f}",
            "Review the budget options and select an affordable configuration.")
    return items


def impact(item, currency):
    cost = money(item["cost"], currency) if item["cost"] is not None else "Quote required"
    change = f"{item['delta']:+d} points" if item["delta"] is not None else "Reassess after verification"
    return f"{cost} · {item.get('dependency', change)}"
