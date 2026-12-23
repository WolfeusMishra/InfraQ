"""Planning estimates for recovery and declared security controls."""


def protection(r, forecast, backup_enabled):
    interval = r.backup_interval
    daily_change = forecast * r.daily_change / 100
    repository = round((forecast + daily_change * max(0, r.retention_days - 1)) / .8, 2)
    # Decimal TB, effective end-to-end throughput supplied by the user.
    restore_hours = round(forecast * 8_000_000 / (r.restore_mbps * 3600), 2)
    offsite = r.offsite == "yes"
    immutable = r.immutable == "yes"
    tested = r.restore_tested == "yes"
    controls = {
        "Administrative MFA": r.mfa == "yes",
        "Management segmentation": r.segmentation == "yes",
        "Encryption at rest": r.encryption == "yes",
        "Central security logging": r.logging == "yes",
        "Patch management": r.patching == "yes",
    }
    score = round(sum(controls.values()) / len(controls) * 100)
    recovery_checks = {
        "Backup configured": backup_enabled,
        "Backup interval meets RPO": backup_enabled and interval <= r.rpo,
        "Estimated full restore meets RTO": backup_enabled and restore_hours <= r.rto,
        "Offsite copy": backup_enabled and offsite,
        "Immutable or offline copy": backup_enabled and immutable,
        "Restore testing": backup_enabled and tested,
    }
    recovery_score = round(sum(recovery_checks.values()) / len(recovery_checks) * 100)
    return dict(required_mbps=forecast * 8_000_000 / (r.rto * 3600), repository=repository, daily_change=round(daily_change, 2), restore_hours=restore_hours,
                interval=interval, recovery_checks=recovery_checks, security=controls,
                security_score=score, recovery_score=recovery_score)
