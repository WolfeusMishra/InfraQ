"""Transparent, preliminary infrastructure sizing and readiness calculations."""

from dataclasses import dataclass
from math import ceil
from infraq.catalog import PROFILES


@dataclass(frozen=True)
class Requirements:
    vms: int = 48
    vcpu: int = 4
    ram_gb: int = 16
    data_tb: float = 40.0
    growth: float = 110.0
    hosts: int = 3
    storage_tb: float = 80.0
    network_gbps: int = 10
    backup: bool = False
    floors: int = 1
    rto: float = 4.0
    rpo: float = 1.0
    parameters_b: float = 0.0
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



def assess(r: Requirements) -> dict:
    ai = r.ai == "yes" or r.workload == "ai"
    cores, ram, host_cost, network, overcommit = PROFILES["ai" if ai else r.workload]
    cpu_hosts = ceil(r.vms * r.vcpu / (cores * overcommit * .75))
    ram_hosts = ceil(r.vms * r.ram_gb / (ram * .75))
    hosts = max(cpu_hosts, ram_hosts, 1) + 1
    current_hosts = r.hosts if r.project == "upgrade" else 0
    current_storage = r.storage_tb if r.project == "upgrade" else 0
    current_network = r.network_gbps if r.project == "upgrade" else 0
    backup = r.backup and r.project == "upgrade"
    gpu_memory = int(r.gpu_memory)
    gpu_required_gb = ceil(r.parameters_b * (16 if r.ai_task == "training" else 2.5)) if ai else 0
    gpus_per_node = r.gpus_per_node if r.cluster == "yes" else 1
    gpu_nodes = max(2 if r.cluster == "yes" else 1, ceil(gpu_required_gb / (gpu_memory * gpus_per_node * .8))) if ai else 0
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
    score = round(sum(value * weight for value, weight in zip(scores.values(), weights)))
    if r.project == "new":
        score = None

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
    if not required:
        required.append(("Validation", "Benchmark the design and test recovery against the business requirements."))
    # Illustrative planning allowances in USD; not current market quotations.
    estimate = (
        max(0, hosts - current_hosts) * host_cost
        + max(0, storage - current_storage) * 180
        + (6000 if current_network < network else 0)
        + (4500 + forecast * 90 if backup_needed and not backup else 0)
        + gpu_add * (18000 + gpus_per_node * 25000)
    )
    return {
        "cores": cores, "ram": ram, "gpu_nodes": gpu_nodes, "gpu_add": gpu_add, "gpus_per_node": gpus_per_node, "gpu_required_gb": gpu_required_gb, "hosts": hosts, "forecast": forecast, "storage": storage,
        "network": network, "score": score, "scores": scores,
        "recommendations": required, "estimate": round(estimate),
        "backup_needed": backup_needed,
        "weight_memory_gb": round(r.parameters_b * 2, 1),
        "storage_type": "Evaluate shared storage" if hosts >= 3 or storage > 40 else "Evaluate local storage",
    }
