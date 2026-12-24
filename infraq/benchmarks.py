"""Illustrative sector planning targets, not regulatory requirements."""
from math import isfinite

# Label, recovery hours, data-loss hours, minimum uplink, priority categories.
INDUSTRIES = {
    "general": ("General business", 8, 4, 10, ()),
    "finance": ("Banking and finance", 1, .25, 25, ("Security controls", "Recovery readiness")),
    "health": ("Healthcare", 2, 1, 25, ("Data protection", "Recovery readiness")),
    "retail": ("Retail and e-commerce", 2, .5, 25, ("Compute", "Host resilience")),
    "manufacturing": ("Manufacturing", 4, 1, 10, ("Host resilience", "Data protection")),
    "education": ("Education", 12, 8, 10, ("Storage", "Security controls")),
    "technology": ("Technology and cloud services", 1, .5, 100, ("Networking", "Compute")),
}

CATEGORIES = {
    "compute": "Compute", "storage": "Storage", "network": "Networking",
    "resilience": "Host resilience", "protection": "Data protection",
    "gpu": "GPU capacity", "budget": "Budget fit", "recovery": "Recovery readiness",
    "security": "Security controls", "industry": "Industry fit",
}


def benchmark(r, recovery, network, backup):
    name, rto, rpo, speed, priorities = INDUSTRIES[r.industry]
    checks = {
        f"Full restore within {rto:g} h": backup and recovery["restore_hours"] <= rto,
        f"Backup interval at most {rpo:g} h": backup and r.backup_interval <= rpo,
        f"Uplink coverage at {speed} GbE or faster": network >= speed,
        "Offsite and isolated backup": backup and r.offsite == "yes" and r.immutable == "yes",
        "All five security controls": recovery["security_score"] == 100,
    }
    return {"name": name, "checks": checks, "score": round(100 * sum(checks.values()) / len(checks))}


def normalized_weights(r, defaults):
    weights = dict(defaults)
    if r.industry != "general":
        weights["Industry fit"] = .15
        for name in INDUSTRIES[r.industry][4]:
            weights[name] *= 1.5
    for key, value in r.weight_overrides:
        if key in weights:
            if not isfinite(value) or not 0 <= value <= 100:
                raise ValueError("Weights must be between 0 and 100.")
            weights[key] = value / 100
    total = sum(weights.values())
    if not total:
        raise ValueError("Set at least one active scoring weight above zero.")
    return {key: value / total for key, value in weights.items()}


def weighted_score(scores, weights):
    return round(sum(scores[key] * value for key, value in weights.items()))
