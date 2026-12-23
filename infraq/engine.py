"""Transparent, preliminary infrastructure sizing and readiness calculations."""

from dataclasses import dataclass
from math import ceil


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


def assess(r: Requirements) -> dict:
    # Illustrative hardware profile: 32 cores / 256 GB per host.
    cpu_hosts = ceil(r.vms * r.vcpu / (32 * 3 * .75))
    ram_hosts = ceil(r.vms * r.ram_gb / (256 * .75))
    hosts = max(cpu_hosts, ram_hosts, 1) + 1
    forecast = round(r.data_tb * (1 + r.growth / 100), 1)
    storage = ceil(forecast / .8)
    network = 25 if r.parameters_b or r.vms >= 40 else 10
    backup_needed = r.data_tb > 0
    scores = {
        "Compute": min(100, round(r.hosts / hosts * 100)),
        "Storage": min(100, round(r.storage_tb / max(storage, 1) * 100)),
        "Networking": min(100, round(r.network_gbps / network * 100)),
        "Host resilience": 100 if r.hosts >= hosts else 40 if r.hosts > 1 else 0,
        "Data protection": 100 if r.backup or not backup_needed else 0,
    }
    weights = (.25, .25, .15, .15, .20)
    score = round(sum(value * weight for value, weight in zip(scores.values(), weights)))
    required = []
    if r.hosts < hosts:
        required.append(("Compute", f"Add {hosts - r.hosts} virtualization host(s), each with 32 cores and 256 GB RAM."))
    if r.storage_tb < storage:
        required.append(("Storage", f"Add {storage - r.storage_tb:g} TB usable storage to meet the planning target."))
    if r.network_gbps < network:
        required.append(("Networking", f"Evaluate redundant {network} GbE links and compatible SFP28 optics where applicable."))
    if backup_needed and not r.backup:
        required.append(("Protection", "Add an isolated backup repository and validate recovery against RTO and RPO."))
    if not required:
        required.append(("Validation", "Benchmark the design and test recovery against the business requirements."))
    # Illustrative planning allowances in USD; not current market quotations.
    estimate = (
        max(0, hosts - r.hosts) * 12500
        + max(0, storage - r.storage_tb) * 180
        + (6000 if r.network_gbps < network else 0)
        + (4500 + forecast * 90 if backup_needed and not r.backup else 0)
    )
    return {
        "hosts": hosts, "forecast": forecast, "storage": storage,
        "network": network, "score": score, "scores": scores,
        "recommendations": required, "estimate": round(estimate),
        "backup_needed": backup_needed,
        "weight_memory_gb": round(r.parameters_b * 2, 1),
        "storage_type": "Evaluate shared storage" if hosts >= 3 or storage > 40 else "Evaluate local storage",
    }
