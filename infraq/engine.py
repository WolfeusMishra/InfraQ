"""Transparent, preliminary infrastructure sizing and readiness calculations."""

from dataclasses import dataclass, replace
from math import ceil
from infraq.catalog import PROFILES, CURRENCIES
from infraq.storage import architecture_plan
from infraq.recovery import protection
from infraq.forecast import DEFAULT_GROWTH
from infraq.workload import choose_server
from infraq.benchmarks import INDUSTRIES, benchmark, normalized_weights, weighted_score


@dataclass(frozen=True)
class Requirements:
    vms: int = 48
    vcpu: int = 4
    ram_gb: int = 16
    data_tb: float = 40.0
    growth: float = DEFAULT_GROWTH
    hosts: int = 3
    storage_tb: float = 80.0
    network_gbps: int = 10
    backup: bool = False
    floors: int = 1
    rto: float = 4.0
    rpo: float = 1.0
    parameters_b: float = 0.0
    industry: str = "general"
    weight_overrides: tuple = ()
    usage: tuple = ()
    budget: float = 75000.0
    project: str = "upgrade"
    workload: str = "virtualization"
    ai: str = "no"
    cluster: str = "no"
    ai_task: str = "inference"
    gpu_memory: str = "80"
    gpus_per_node: int = 4
    existing_gpu_nodes: int = 0
    existing_gpus_per_node: int = 4
    existing_gpu_memory: int = 80
    currency: str = "USD"
    drive_sizes: str = ""
    cold_drive_sizes: str = ""
    capacity_mode: str = "auto"
    capacity_target: float = 100.0
    storage_arch: str = "dedicated"
    drive_media: str = "auto"
    flash_percent: int = 30
    drive_bays: int = 12
    backup_interval: float = 4.0
    retention_days: int = 30
    daily_change: float = 5.0
    restore_mbps: float = 1000.0
    offsite: str = "no"
    immutable: str = "no"
    restore_tested: str = "no"
    mfa: str = "no"
    segmentation: str = "no"
    encryption: str = "no"
    logging: str = "no"
    patching: str = "no"
    raid: str = "Auto"
    uplink: str = "Auto"
    redundant_network: str = "yes"
    license_basis: str = "core"
    planned_hosts: int = 0
    planned_gpu_nodes: int = 0
    planned_backup: str = "yes"




def assess(r: Requirements) -> dict:
    ai = r.ai == "yes" or r.workload == "ai"
    cores, ram, host_cost, network, overcommit = PROFILES["ai" if ai else r.workload]
    vm_capacity = int(min(cores * overcommit * .75 / r.vcpu, ram * .75 / r.ram_gb))
    hosts = max(ceil(r.vms / max(vm_capacity, 1)), 1) + 1
    if r.usage:
        cores, ram, host_cost, vm_capacity, hosts = choose_server(r, overcommit)
    current_hosts = r.hosts if r.project == "upgrade" else 0
    current_storage = r.storage_tb if r.project == "upgrade" else 0
    current_network = r.network_gbps if r.project == "upgrade" else 0
    backup = r.backup and r.project == "upgrade"
    gpu_memory = int(r.gpu_memory)
    gpu_required_gb = ceil(r.parameters_b * (16 if r.ai_task == "training" else 2.5)) if ai else 0
    gpus_per_node = r.gpus_per_node if r.cluster == "yes" else 1
    gpu_nodes = max(2 if r.cluster == "yes" else 1, ceil(gpu_required_gb / (gpu_memory * gpus_per_node * .8))) if ai else 0
    if ai and r.usage:
        gpu_required_gb = max(gpu_required_gb, ceil(r.usage[3][1]))
        gpu_nodes = max(gpu_nodes, ceil(r.usage[2][1] / (.8 * gpus_per_node)),
                        ceil(gpu_required_gb / (gpu_memory * gpus_per_node * .8)))
    existing_gpu_nodes = r.existing_gpu_nodes if r.project == "upgrade" else 0
    existing_gpu_capacity = existing_gpu_nodes * r.existing_gpus_per_node * r.existing_gpu_memory
    gpu_target_capacity = gpu_nodes * gpu_memory * gpus_per_node
    gpu_gap = max(0, gpu_target_capacity - existing_gpu_capacity)
    if ai and existing_gpu_nodes and r.cluster == "yes" and r.existing_gpus_per_node < 2:
        gpu_gap = gpu_target_capacity
    gpu_add = max(ceil(gpu_gap / (gpu_memory * gpus_per_node)), gpu_nodes - existing_gpu_nodes, 0) if ai else 0
    forecast = round(r.data_tb * (1 + r.growth / 100), 1)
    storage = ceil(forecast / .8)
    network = max(network, 25 if r.vms >= 40 else 10)
    if r.industry != "general":
        network = max(network, INDUSTRIES[r.industry][3])
    proposed_network = network if r.uplink == "Auto" else int(r.uplink)
    configured_hosts = r.planned_hosts or hosts
    configured_gpu = r.planned_gpu_nodes or gpu_nodes
    configured_backup = r.planned_backup == "yes"
    storage_design = architecture_plan(storage, r, ai, configured_hosts)
    recovery = protection(r, forecast, configured_backup if r.project == "new" else backup)
    workload_storage = None
    if storage_design["selected"]["usable"] < storage:
        try:
            workload_storage = architecture_plan(storage, replace(r, capacity_mode="auto"), ai, configured_hosts)
        except ValueError:
            pass
    uplink_name = {10:"10GBASE-T / SFP+",25:"25G SFP28",40:"40G QSFP+",100:"100G QSFP28",200:"200G QSFP56",400:"400G QSFP-DD"}.get(proposed_network, f"{proposed_network} GbE")
    link_count = (configured_hosts + configured_gpu) * (2 if r.redundant_network == "yes" else 1)
    network_switches = max(2 if r.redundant_network == "yes" else 1, ceil(link_count / 40))
    active_hosts = max(1, configured_hosts - 1)
    distributed = min(r.vms, active_hosts * vm_capacity)
    vm_base, vm_extra = divmod(distributed, active_hosts)
    license_count = {"core": configured_hosts * cores, "host": configured_hosts, "vm": r.vms}[r.license_basis]

    backup_needed = r.data_tb > 0 or ai or r.vms > 0
    scores = {
        "Compute": min(100, round(current_hosts / hosts * 100)),
        "Storage": min(100, round(current_storage / max(storage, 1) * 100)),
        "Networking": min(100, round(current_network / network * 100)),
        "Host resilience": 100 if current_hosts >= hosts else 40 if current_hosts > 1 else 0,
        "Data protection": 100 if backup or not backup_needed else 0,
    }
    weights = (.25, .25, .15, .15, .20)
    if r.workload == "database":
        weights = (.20, .30, .10, .15, .25)
    elif r.workload in ("analytics", "hpc"):
        weights = (.30, .20, .25, .15, .10)
    if ai:
        scores["GPU capacity"] = min(100, round(existing_gpu_capacity / max(gpu_target_capacity, 1) * 100)) if not gpu_add else min(90, round(existing_gpu_capacity / max(gpu_target_capacity, 1) * 100), round(existing_gpu_nodes / gpu_nodes * 100))
        weights = (.15, .15, .20, .10, .10, .30)
    if r.project == "new":
        scores = {
            "Compute": min(100, round(configured_hosts / hosts * 100)) if vm_capacity else 0,
            "Storage": round(min(1, storage_design["selected"]["usable"] / max(storage, 1)) * 60 + storage_design["suitability"] * .4) if storage else 100,
            "Networking": min(100, round(proposed_network / network * 100)) * (1 if r.redundant_network == "yes" else .65),
            "Host resilience": 100 if configured_hosts >= hosts else 50 if configured_hosts > 1 else 0,
            "Data protection": 100 if configured_backup else 0,
        }
        if ai:
            scores["GPU capacity"] = min(100, round(configured_gpu / gpu_nodes * 100))
        scores = {key: round(value) for key, value in scores.items()}
    

    required = []
    if current_hosts < hosts:
        required.append(("Compute", f"Add {hosts - current_hosts} compute host(s), each with {cores} cores and {ram} GB RAM."))
    if current_storage < storage:
        required.append(("Storage", f"Add {storage - current_storage:g} TB usable storage to meet the planning target."))
    if current_network < network:
        required.append(("Networking", f"Evaluate redundant {network} GbE links and compatible optics and switching where applicable."))
    if backup_needed and not backup:
        required.append(("Protection", "Add an isolated backup repository and validate recovery against RTO and RPO."))
    if gpu_add:
        required.append(("GPU cluster", f"Add {gpu_add} GPU node(s) with {gpus_per_node} × {gpu_memory} GB GPUs. Benchmark the model, interconnect and training/inference memory."))
    if not vm_capacity:
        required.append(("VM fit", "A single VM exceeds the selected host profile at target utilization. Select a larger server before deployment."))
    if storage_design["suitability"] < 100:
        required.append(("RAID", f"Consider {storage_design['recommended']} for the workload; selected {storage_design['selected']['raid']} has a lower suitability score."))
    if r.project == "new" and configured_hosts < hosts:
        required.append(("VM capacity", f"Increase planned compute hosts from {configured_hosts} to {hosts} for N+1 capacity."))
    if r.project == "new" and configured_gpu < gpu_nodes:
        required.append(("GPU capacity", f"Increase the proposed GPU node count from {configured_gpu} to {gpu_nodes}."))
    if r.project == "new" and r.redundant_network == "no":
        required.append(("Network availability", "Use redundant host uplinks to independent switches."))
    if r.project == "new" and proposed_network < network:
        required.append(("Uplinks", f"Increase selected uplink from {proposed_network} to {network} GbE."))
    if r.project == "new" and not configured_backup:
        required.append(("Backup", "Add planned backup protection to meet recovery objectives."))
    if storage_design["selected"]["usable"] < storage:
        required.append(("Storage shortfall", f"Increase usable capacity from {storage_design['selected']['usable']:g} TB to the {storage:g} TB workload target."))
    if r.storage_arch == "internal":
        required.append(("Internal storage", "Validate per-host data distribution, network replication and failover; local RAID does not provide shared storage or host-level data replication."))
    for label, passed in recovery["recovery_checks"].items():
        if not passed:
            required.append(("Recovery", label + " — requires improvement or verification."))
    for label, passed in recovery["security"].items():
        if not passed:
            required.append(("Security", f"Implement or verify {label.lower()}."))
    if not required:
        required.append(("Validation", "Benchmark the design and test recovery against the business requirements."))
    # Illustrative planning allowances in USD; not current market quotations.
    estimate = (
        max(0, hosts - current_hosts) * host_cost
        + max(0, storage - current_storage) * 180
        + (6000 if current_network < network else 0)
        + (4500 + recovery["repository"] * 90 * (2 if r.offsite == "yes" else 1) if backup_needed and not backup else 0)
        + gpu_add * (18000 + gpus_per_node * 25000)
    )
    if r.project == "new":
        estimate = configured_hosts * host_cost + storage_design["selected"]["cost"] + network_switches * 6000
        estimate += (4500 + recovery["repository"] * 90 * (2 if r.offsite == "yes" else 1)) if configured_backup else 0
        estimate += configured_gpu * (18000 + gpus_per_node * 25000)
        affordability = min(100, round((r.budget / CURRENCIES[r.currency][1]) / max(estimate, 1) * 100))
        scores["Budget fit"] = affordability
    scores["Recovery readiness"] = recovery["recovery_score"]
    scores["Security controls"] = recovery["security_score"]
    weighting = {key: value * (.72 if r.project == "new" else .8)
                 for key, value in zip(scores, weights)}
    if r.project == "new":
        weighting["Budget fit"] = .08
    weighting.update({"Recovery readiness": .1, "Security controls": .1})
    sector = benchmark(r, recovery, proposed_network if r.project == "new" else current_network,
                       configured_backup if r.project == "new" else backup)
    if r.industry != "general":
        scores["Industry fit"] = sector["score"]
        required.extend(("Industry benchmark", name) for name, passed in sector["checks"].items() if not passed)
    weighting = normalized_weights(r, weighting)
    score = weighted_score(scores, weighting)
    return {
        "benchmark": sector, "weights": weighting, "recovery": recovery, "storage_design": storage_design, "workload_storage": workload_storage, "configured_hosts": configured_hosts,
        "configured_gpu": configured_gpu, "configured_backup": configured_backup,
        "uplink_name": uplink_name, "proposed_network": proposed_network, "link_count": link_count,
        "network_switches": network_switches, "vm_capacity": vm_capacity, "active_hosts": active_hosts,
        "vm_base": vm_base, "vm_extra": vm_extra, "unplaced_vms": r.vms-distributed,
        "host_cost": host_cost, "license_count": license_count, "cores": cores, "ram": ram, "gpu_nodes": gpu_nodes, "gpu_add": gpu_add, "gpus_per_node": gpus_per_node, "gpu_required_gb": gpu_required_gb, "hosts": hosts, "forecast": forecast, "storage": storage,
        "network": network, "score": score, "scores": scores,
        "recommendations": required, "estimate": round(estimate),
        "backup_needed": backup_needed,
        "weight_memory_gb": round(r.parameters_b * 2, 1),
        "storage_type": {"dedicated": "Dedicated array", "nvme": "All-NVMe array", "hybrid": "Separate SSD/HDD tiers", "internal": "Server-local RAID"}[r.storage_arch],
    }
