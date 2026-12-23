"""Homogeneous RAID group sizing with dedicated hot spares."""
from math import ceil, isfinite
from infraq.catalog import DRIVE_CATALOG

RAIDS = ("RAID 0", "RAID 1", "RAID 5", "RAID 6", "RAID 10")


def parse_drive_sizes(value):
    try:
        sizes = sorted(set(float(item.strip()) for item in value.split(",")))
    except ValueError:
        raise ValueError("Enter comma-separated drive sizes in TB.") from None
    if not 1 <= len(sizes) <= 24 or any(not isfinite(x) or not .1 <= x <= 245.76 for x in sizes):
        raise ValueError("Enter 1–24 distinct drive sizes between 0.1 and 245.76 TB.")
    return sizes


def recommended_raid(workload, ai):
    return "RAID 10" if workload in ("database", "virtualization") else "RAID 6"


def raid_layout(target_tb, drive_tb, raid, mode="usable", max_bays=None):
    # Generic maximum 12 active drives per group. RAID 1 is a two-drive mirror.
    widths = {"RAID 0": range(1, 13), "RAID 1": (2,), "RAID 5": range(3, 13),
              "RAID 6": range(4, 13), "RAID 10": range(4, 13, 2)}[raid]
    candidates = []
    for width in widths:
        data_disks = {"RAID 0": width, "RAID 1": 1, "RAID 5": width - 1,
                      "RAID 6": width - 2, "RAID 10": width // 2}[raid]
        group_raw = (width + (raid != "RAID 0")) * drive_tb
        group_usable = data_disks * drive_tb
        unit_capacity = group_raw if mode == "raw" else group_usable
        groups = max(1, ceil(target_tb / unit_capacity)) if target_tb else 0
        if max_bays is not None and groups * (width + (raid != "RAID 0")) > max_bays:
            continue
        spare = 0 if raid == "RAID 0" else groups
        active = groups * width
        usable = groups * data_disks * drive_tb
        candidates.append(dict(drive_tb=drive_tb, raid=raid, group_width=width, groups=groups,
                               active=active, spares=spare, total=active+spare, usable=round(usable, 3),
                               raw=round((active+spare)*drive_tb, 3)))
    if not candidates:
        return None
    return min(candidates, key=lambda row: (row["raw"] - target_tb if mode == "raw" else row["total"], row["total"], row["usable"], row["group_width"]))


def storage_plan(target, drive_sizes, raid, workload, ai):
    recommendation = recommended_raid(workload, ai)
    chosen = recommendation if raid == "Auto" else raid
    alternatives = [raid_layout(target, size, chosen) for size in parse_drive_sizes(drive_sizes)]
    selected = min(alternatives, key=lambda row: (row["raw"] * 180 + row["total"] * 300, row["total"], row["usable"]))
    ideal = raid_layout(target, selected["drive_tb"], recommendation)
    fit = 100 if chosen == recommendation else 70 if chosen in ("RAID 1", "RAID 6", "RAID 10") else 45 if chosen == "RAID 5" else 0
    return dict(recommended=recommendation, selected=selected, alternatives=alternatives,
                ideal=ideal, suitability=fit)


def media_sizes(media, custom):
    if not custom.strip():
        return DRIVE_CATALOG[media][1]
    sizes = parse_drive_sizes(custom)
    allowed = DRIVE_CATALOG[media][1]
    if any(size not in allowed for size in sizes):
        raise ValueError(f"Some drive sizes are outside the {DRIVE_CATALOG[media][0]} catalog. Choose a listed capacity or leave the field blank.")
    return sizes


def plan_pool(target, mode, media, custom, raid, tier, copies=1, bays=None):
    alternatives = []
    for size in media_sizes(media, custom):
        row = raid_layout(target / copies, size, raid, mode, bays)
        if row is None:
            continue
        per_host = row["total"]
        for key in ("groups", "active", "spares", "total", "raw", "usable"):
            row[key] = round(row[key] * copies, 3)
        row.update(media=media, tier=tier, per_host=per_host if copies > 1 or bays is not None else None,
                   cost=round(row["raw"] * DRIVE_CATALOG[media][2] + row["total"] * 300))
        alternatives.append(row)
    if not alternatives:
        raise ValueError("No supported drive capacity meets this target within the selected per-server bay count. Increase drive bays, server count, or use dedicated storage.")
    key = (lambda row: (row["raw"] - target, row["cost"], row["total"])) if mode == "raw" else (lambda row: (row["cost"], row["total"], row["usable"]))
    return min(alternatives, key=key), alternatives


def architecture_plan(target, r, ai, hosts):
    recommended = recommended_raid(r.workload, ai)
    chosen = recommended if r.raid == "Auto" else r.raid
    mode = "raw" if r.capacity_mode == "raw" else "usable"
    request = r.capacity_target if r.capacity_mode in ("raw", "usable") else target
    if r.capacity_mode in ("raw", "usable") and request <= 0:
        raise ValueError("Enter a positive raw or usable capacity target.")
    media = r.drive_media
    if media == "auto":
        media = "nvme" if ai or r.workload == "database" else "sas_ssd"
    custom = r.drive_sizes if r.capacity_mode == "drives" else ""
    if r.storage_arch == "nvme":
        if r.drive_media not in ("auto", "nvme"):
            raise ValueError("An all-NVMe storage design requires NVMe drives.")
        media = "nvme"
    if r.storage_arch == "hybrid":
        if r.drive_media == "auto":
            media = "sas_ssd"
        if media not in ("sas_ssd", "sata_ssd"):
            raise ValueError("Hybrid storage requires SAS or SATA SSDs and an independent matching HDD tier. NVMe and nearline SAS cannot share this configuration.")
        cold_media = "nl_sas" if media == "sas_ssd" else "sata_hdd"
        hot, hot_options = plan_pool(request * r.flash_percent / 100, mode, media, custom, chosen, "Flash tier")
        cold, cold_options = plan_pool(request * (100-r.flash_percent) / 100, mode, cold_media, r.cold_drive_sizes if r.capacity_mode == "drives" else "", "RAID 6", "Capacity tier")
        selected_pools = [hot, cold]
        alternatives = hot_options + cold_options
    else:
        copies = hosts if r.storage_arch == "internal" else 1
        bays = r.drive_bays if r.storage_arch == "internal" else None
        row, alternatives = plan_pool(request, mode, media, custom, chosen, "Internal per-server" if bays else "Primary pool", copies, bays)
        selected_pools = [row]
    total = {key: round(sum(p[key] for p in selected_pools), 3) for key in ("active", "spares", "total", "usable", "raw", "cost")}
    fit = 100 if chosen == recommended else 70 if chosen in ("RAID 1", "RAID 6", "RAID 10") else 45 if chosen == "RAID 5" else 0
    if (ai or r.workload == "database") and media in ("nl_sas", "sata_hdd", "sas_10k", "sas_15k"):
        fit = min(fit, 45)
    if r.storage_arch == "internal":
        fit = min(fit, 80) if hosts > 1 else fit
    return dict(recommended=recommended, selected={**total, "raid": chosen}, pools=selected_pools,
                alternatives=alternatives, suitability=fit, request=request, mode=mode, architecture=r.storage_arch)
