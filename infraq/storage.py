"""Homogeneous RAID group sizing with dedicated hot spares."""
from math import ceil, isfinite

RAIDS = ("RAID 0", "RAID 1", "RAID 5", "RAID 6", "RAID 10")


def parse_drive_sizes(value):
    try:
        sizes = sorted(set(float(item.strip()) for item in value.split(",")))
    except ValueError:
        raise ValueError("Enter comma-separated drive sizes in TB.") from None
    if not 1 <= len(sizes) <= 12 or any(not isfinite(x) or not .1 <= x <= 100 for x in sizes):
        raise ValueError("Enter 1–12 distinct drive sizes between 0.1 and 100 TB.")
    return sizes


def recommended_raid(workload, ai):
    return "RAID 10" if workload in ("database", "virtualization") else "RAID 6"


def raid_layout(target_tb, drive_tb, raid):
    # Generic maximum 12 active drives per group. RAID 1 is a two-drive mirror.
    widths = {"RAID 0": range(1, 13), "RAID 1": (2,), "RAID 5": range(3, 13),
              "RAID 6": range(4, 13), "RAID 10": range(4, 13, 2)}[raid]
    candidates = []
    for width in widths:
        data_disks = {"RAID 0": width, "RAID 1": 1, "RAID 5": width - 1,
                      "RAID 6": width - 2, "RAID 10": width // 2}[raid]
        groups = max(1, ceil(target_tb / (data_disks * drive_tb))) if target_tb else 0
        spare = 0 if raid == "RAID 0" else groups
        active = groups * width
        usable = groups * data_disks * drive_tb
        candidates.append(dict(drive_tb=drive_tb, raid=raid, group_width=width, groups=groups,
                               active=active, spares=spare, total=active+spare, usable=round(usable, 3),
                               raw=round((active+spare)*drive_tb, 3)))
    return min(candidates, key=lambda row: (row["total"], row["usable"], row["group_width"]))


def storage_plan(target, drive_sizes, raid, workload, ai):
    recommendation = recommended_raid(workload, ai)
    chosen = recommendation if raid == "Auto" else raid
    alternatives = [raid_layout(target, size, chosen) for size in parse_drive_sizes(drive_sizes)]
    selected = min(alternatives, key=lambda row: (row["raw"] * 180 + row["total"] * 300, row["total"], row["usable"]))
    ideal = raid_layout(target, selected["drive_tb"], recommendation)
    fit = 100 if chosen == recommendation else 70 if chosen in ("RAID 1", "RAID 6", "RAID 10") else 45 if chosen == "RAID 5" else 0
    return dict(recommended=recommendation, selected=selected, alternatives=alternatives,
                ideal=ideal, suitability=fit)
