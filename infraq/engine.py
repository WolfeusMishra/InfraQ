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
    existing_cores: int = 0
    existing_ram_gb: int = 0
    added_hosts: int = 0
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




def evaluate(r: Requirements) -> dict:
    ai = r.ai == "yes" or r.workload == "ai"
    cores, ram, host_cost, network, overcommit = PROFILES["ai" if ai else r.workload]
    vm_capacity = int(min(cores * overcommit * .75 / r.vcpu, ram * .75 / r.ram_gb))
    hosts = max(ceil(r.vms / max(vm_capacity, 1)), 1) + 1
    if r.usage:
        cores, ram, host_cost, vm_capacity, hosts = choose_server(r, overcommit)
    current_hosts = r.hosts if r.project == "upgrade" else 0
    installed_cores = r.existing_cores or cores
    installed_ram = r.existing_ram_gb or ram
    installed_slots = int(min(installed_cores * overcommit * .75 / r.vcpu, installed_ram * .75 / r.ram_gb))
    # One reference host represents the recommended profile. Include VM fit
    # so an undersized host cannot earn credit for VMs it cannot run.
    fraction = min(1, installed_cores / cores, installed_ram / ram, installed_slots / max(vm_capacity, 1))
    equivalents = current_hosts * fraction + r.added_hosts
    missing_hosts = max(0, ceil(hosts - equivalents - 1e-9)) if vm_capacity else 0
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
        "Compute": min(100, round(equivalents / hosts * 100) if vm_capacity else 0),
        "Storage": min(100, round(current_storage / max(storage, 1) * 100)),
        "Networking": min(100, round(current_network / network * 100)),
        "Host resilience": 100 if equivalents >= hosts and vm_capacity else 40 if current_hosts + r.added_hosts > 1 else 0,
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
    

    # Illustrative planning allowances in USD; not current market quotations.
    estimate = (
        missing_hosts * host_cost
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
    weighting = normalized_weights(r, weighting)
    score = weighted_score(scores, weighting)
    result = {
        "benchmark": sector, "weights": weighting, "recovery": recovery, "storage_design": storage_design, "workload_storage": workload_storage, "configured_hosts": configured_hosts,
        "configured_gpu": configured_gpu, "configured_backup": configured_backup,
        "uplink_name": uplink_name, "proposed_network": proposed_network, "link_count": link_count,
        "network_switches": network_switches, "vm_capacity": vm_capacity, "active_hosts": active_hosts,
        "vm_base": vm_base, "vm_extra": vm_extra, "unplaced_vms": r.vms-distributed,
        "equivalents": equivalents, "missing_hosts": missing_hosts, "installed_cores": installed_cores, "installed_ram": installed_ram,
        "host_cost": host_cost, "license_count": license_count, "cores": cores, "ram": ram, "gpu_nodes": gpu_nodes, "gpu_add": gpu_add, "gpus_per_node": gpus_per_node, "gpu_required_gb": gpu_required_gb, "hosts": hosts, "forecast": forecast, "storage": storage,
        "network": network, "score": score, "scores": scores,
        "estimate": round(estimate),
        "backup_needed": backup_needed,
        "weight_memory_gb": round(r.parameters_b * 2, 1),
        "storage_type": {"dedicated": "Dedicated array", "nvme": "All-NVMe array", "hybrid": "Separate SSD/HDD tiers", "internal": "Server-local RAID"}[r.storage_arch],
    }
    return result


def assess(r: Requirements) -> dict:
    from infraq.checklist import build_checklist
    result = evaluate(r)
    result["checklist"] = build_checklist(r, result, evaluate)
    result["recommendations"] = [(item["category"], item["action"]) for item in result["checklist"]]
    return result
