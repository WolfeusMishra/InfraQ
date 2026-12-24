"""InfraQ's dependency-free initial Python web application."""

from dataclasses import fields
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit, urlencode
import argparse
import math
import base64
from http.cookies import SimpleCookie
from infraq.catalog import CURRENCIES, WORKLOADS, GPU_MEMORY, money, FX_DATE, FX_SOURCE, DRIVE_CATALOG, DRIVE_SOURCES
from infraq.storage import RAIDS, parse_drive_sizes

from infraq.engine import Requirements, assess
from infraq.layout import evaluate_layout
from infraq.checklist import impact
from infraq.benchmarks import INDUSTRIES, CATEGORIES
from infraq.optimizer import budget_plan
from infraq.forecast import monthly_history, train
from infraq.workload import LABELS, HEADER, parse_usage, train_usage, encode_usage, decode_usage
from infraq.report import report_pdf
from infraq.designer import DesignStore
from infraq.designer_view import CSRF, render_designer

ROOT = Path(__file__).resolve().parent
DESIGNS = DesignStore(ROOT / ".infraq" / "new-design.json", blank=True)
LIMITS = {
    "existing_cores": (0, 1024), "existing_ram_gb": (0, 65536),
    "vms": (1, 100000), "vcpu": (1, 256), "ram_gb": (1, 65536),
    "data_tb": (0, 10000000), "growth": (0, 10000), "hosts": (0, 100000),
    "storage_tb": (0, 10000000), "network_gbps": (0, 1600),
    "floors": (1, 100), "rto": (.01, 8760), "rpo": (.01, 8760),
    "parameters_b": (0, 10000), "budget": (0, 1000000000),
    "capacity_target": (.1, 10000000), "flash_percent": (1, 99), "drive_bays": (1, 64),
    "backup_interval": (.01, 8760), "retention_days": (1, 3650), "daily_change": (0, 100),
    "restore_mbps": (1, 400000),
    "planned_hosts": (0, 100000), "planned_gpu_nodes": (0, 10000), "gpus_per_node": (2, 16), "existing_gpu_nodes": (0, 10000), "existing_gpus_per_node": (1, 16), "existing_gpu_memory": (1, 512),
}


CHOICES = {
    "project": {"upgrade": "Existing data centre / upgrade", "new": "Brand-new data centre"},
    "workload": WORKLOADS,
    "industry": {key: value[0] for key, value in INDUSTRIES.items()},
    "ai": {"no": "Conventional data centre", "yes": "AI data centre / AI workloads"},
    "cluster": {"no": "Standalone GPU nodes", "yes": "Multi-GPU cluster"},
    "ai_task": {"inference": "Inference", "training": "Training"},
    "gpu_memory": {key: f"{value} GB per GPU" for key, value in GPU_MEMORY.items()},
    "currency": {key: key for key in CURRENCIES},
    "raid": {key: key for key in ("Auto", *RAIDS)},
    "uplink": {"Auto":"Automatically size", **{str(n):f"{n} GbE" for n in (10,25,40,100,200,400)}},
    "redundant_network": {"yes":"Dual uplinks", "no":"Single uplink"},
    "license_basis": {"core":"Per physical core", "host":"Per host", "vm":"Per VM"},
    "planned_backup": {"yes":"Include backup", "no":"No backup planned"},
    "capacity_mode": {"auto":"Size from workload and growth", "drives":"Enter available drive capacities", "raw":"Specify total raw capacity", "usable":"Specify total usable capacity"},
    "storage_arch": {"dedicated":"Dedicated storage array", "nvme":"All-NVMe storage", "hybrid":"Hybrid SSD + HDD storage", "internal":"Internal server storage"},
    "drive_media": {"auto":"Recommend drive media", **{key: value[0] for key,value in DRIVE_CATALOG.items()}},
    **{key: {"yes":"Yes / planned", "no":"No / unknown"} for key in ("offsite","immutable","restore_tested","mfa","segmentation","encryption","logging","patching")},

}

def parse_requirements(query):
    default = Requirements()
    params = parse_qs(query, keep_blank_values=True)
    values = {}
    for field in fields(default):
        name = field.name
        original = getattr(default, name)
        if name == "growth" and not params.get(name, [""])[0].strip():
            continue
        if name == "backup":
            values[name] = params.get(name, ["0"])[0] == "1"
        elif name in ("drive_sizes", "cold_drive_sizes") and name in params:
            if params[name][0].strip():
                parse_drive_sizes(params[name][0])
            values[name] = params[name][0]
        elif name in CHOICES and name in params:
            if params[name][0] not in CHOICES[name]:
                raise ValueError(f"Choose a valid {name}.")
            values[name] = params[name][0]
        elif name == "usage":
            if params.get("usage", [""])[0]:
                values[name] = decode_usage(params["usage"][0])
        elif name in ("weight_overrides", "added_hosts"):
            continue
        elif name in params:
            try:
                value = type(original)(params[name][0])
                low, high = LIMITS[name]
                if not math.isfinite(value) or not low <= value <= high:
                    raise ValueError(name)
                values[name] = value
            except ValueError:
                raise ValueError(f"Enter a valid value for {name.replace('_', ' ')}.")
    if "capacity_mode" not in params and values.get("drive_sizes"):
        old_default = "1.92, 3.84, 7.68, 12, 18"
        if values["drive_sizes"] != old_default:
            values["capacity_mode"] = "drives"
        else:
            values["drive_sizes"] = ""
    overrides = []
    for key, category in CATEGORIES.items():
        raw = params.get("weight_" + key, [""])[0].strip()
        if raw:
            try:
                weight = float(raw)
            except ValueError:
                raise ValueError(f"Enter a numeric weight for {category}.") from None
            if not math.isfinite(weight) or not 0 <= weight <= 100:
                raise ValueError(f"{category} weight must be between 0 and 100.")
            overrides.append((category, weight))
    values["weight_overrides"] = tuple(overrides)
    if values.get("usage") and any(row[1] for row in values["usage"][2:]):
        values["ai"] = "yes"
    return Requirements(**values)


def input_field(name, label, value, hint=""):
    low, high = LIMITS[name]
    step = "1" if isinstance(value, int) else "any"
    return f'<label>{label}<input type="number" name="{name}" value="{value:g}" min="{low}" max="{high}" step="{step}" required><small>{hint}</small></label>'


def dropdown(name, label, value):
    options = "".join(f'<option value="{key}" {"selected" if key == value else ""}>{escape(text)}</option>' for key, text in CHOICES[name].items())
    return f'<label>{label}<select name="{name}">{options}</select></label>'


def intake(r, error="", history="", telemetry=""):
    profile = "".join(dropdown(n, label, getattr(r, n)) for n, label in [
        ("project", "Project type"), ("industry", "Industry benchmark"), ("workload", "Primary workload"),
        ("ai", "Data centre type"), ("currency", "Cost currency")])
    overrides = dict(r.weight_overrides)
    weight_fields = "".join(
        f'<label>{category}<input type="number" name="weight_{key}" min="0" max="100" step="any" value="{overrides.get(category, "")}" placeholder="Default"></label>'
        for key, category in CATEGORIES.items())
    ai_fields = "".join(dropdown(n, label, getattr(r, n)) for n, label in [
        ("cluster", "GPU deployment"), ("ai_task", "AI workload"), ("gpu_memory", "Target GPU memory")])
    ai_fields += input_field("parameters_b", "Model parameters (billions)", r.parameters_b)
    ai_fields += input_field("gpus_per_node", "GPUs per cluster node", r.gpus_per_node)
    existing = "".join(input_field(n, label, getattr(r,n)) for n,label in [
        ("hosts","Existing hosts"), ("existing_cores","Physical cores per existing host"),
        ("existing_ram_gb","RAM per existing host (GB)"),("storage_tb","Existing usable storage (TB)"),
        ("network_gbps","Existing network (Gbps)"),("existing_gpu_nodes","Existing GPU nodes"),
        ("existing_gpus_per_node","Existing GPUs per node"),("existing_gpu_memory","Existing GPU memory (GB per GPU)")])
    target = "".join(input_field(n,label,getattr(r,n)) for n,label in [
        ("vms","Virtual machines"),("vcpu","vCPU per VM"),("ram_gb","RAM per VM (GB)"),
        ("data_tb","Current or expected data (TB)"),("growth","Data growth over 12 months (%)"),
        ("floors","Number of floors"),("rto","RTO (hours)"),("rpo","RPO (hours)"),("budget","Budget in selected currency")])
    storage_fields = dropdown("capacity_mode","Sizing method",r.capacity_mode) + dropdown("storage_arch","Storage architecture",r.storage_arch) + dropdown("drive_media","Drive media / interface",r.drive_media) + dropdown("raid","RAID level",r.raid)
    storage_fields += f'<label id="drive-sizes-field">Available primary drive capacities (TB)<input name="drive_sizes" value="{escape(r.drive_sizes, quote=True)}" placeholder="e.g. 1.92, 3.84, 7.68"><small>Leave blank to use the selected media catalog.</small></label>'
    storage_fields += f'<label id="cold-sizes-field">Available capacity-tier drive capacities (TB)<input name="cold_drive_sizes" value="{escape(r.cold_drive_sizes, quote=True)}" placeholder="e.g. 12, 16, 20"><small>Separate matching HDD tier.</small></label>'
    storage_fields += input_field("capacity_target","Total capacity target (TB)",r.capacity_target,"Raw includes hot spares; usable excludes parity and spares.")
    storage_fields += input_field("flash_percent","Hybrid flash capacity share (%)",r.flash_percent)
    storage_fields += input_field("drive_bays","Available drive bays per server",r.drive_bays)
    storage_fields += '<div id="media-hint" class="note"></div>'
    recovery_fields = "".join(input_field(n,label,getattr(r,n)) for n,label in [
        ("backup_interval","Backup interval (hours)"),("retention_days","Retention (days)"),
        ("daily_change","Daily data change (%)"),("restore_mbps","Effective restore throughput (Mbps)")])
    recovery_fields += "".join(dropdown(n,label,getattr(r,n)) for n,label in [
        ("offsite","Offsite recovery copy"),("immutable","Immutable / offline backup"),("restore_tested","Recovery restore tested")])
    security_fields = "".join(dropdown(n,label,getattr(r,n)) for n,label in [
        ("mfa","Administrative MFA"),("segmentation","Management network segmented"),("encryption","Encryption at rest"),("logging","Central logging"),("patching","Patch management")])
    network_fields = dropdown("uplink","Selected host uplink",r.uplink) + dropdown("redundant_network","Network redundancy",r.redundant_network) + dropdown("license_basis","License counting basis",r.license_basis)
    proposed_fields = input_field("planned_hosts","Proposed compute hosts",r.planned_hosts,"0 = automatic sizing") + input_field("planned_gpu_nodes","Proposed GPU nodes",r.planned_gpu_nodes,"0 = automatic sizing") + dropdown("planned_backup","Proposed backup",r.planned_backup)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>InfraQ | Project intake</title><link rel="stylesheet" href="/style.css"><script src="/intake.js" defer></script></head><body>
    <aside class="sidebar"><a class="brand" href="/"><span class="logo">IQ</span><span>Infra<span class="mint">Q</span><small>WOLFEUS LAKEHOUSE</small></span></a><div class="nav-label">WORKSPACE</div><nav><a class="active" href="/"><i>◈</i> Project intake</a><a href="/handbook"><i>▤</i> Handbook</a><a href="/catalog"><i>▤</i> Hardware catalog</a></nav><div class="aside-footer">Wolfeus Lakehouse AI <small>v1.0 · Planning workspace</small></div></aside>
    <main><header><div><div class="crumb">Workspace / Project intake</div><h1>Plan your infrastructure</h1><p>Tell us about the project and workload to calculate an appropriate architecture.</p></div></header>
    <form method="post" action="/forecast"><section class="panel"><h2>Project profile</h2><div class="form-grid">{profile}</div></section>
    <section class="panel form-panel"><details><summary>Customize scoring weights</summary><p>Use 0–100 relative points. Blank fields use profile defaults. Active weights are normalized to 100%. GPU applies to AI, budget fit to new builds and industry fit to sector profiles.</p><div class="form-grid">{weight_fields}</div></details></section>
    <section id="ai-inputs" class="panel form-panel"><h2>AI &amp; GPU requirements</h2><p>Preliminary model sizing and GPU topology.</p><div class="form-grid">{ai_fields}</div></section>
    <section class="panel form-panel"><h2>Workload &amp; recovery targets</h2><div class="form-grid">{target}</div>
    <details {"open" if telemetry or r.usage else ""}><summary>Wolfeus Lakehouse AI · Size servers from actual usage</summary>
    <p>Paste 72–336 consecutive hourly peaks for the whole workload in UTC. Use physical CPU cores, RAM in GB, GPU equivalents and total GPU memory in GB. Use zero for both GPU fields on CPU-only systems.</p>
    <label>Hourly usage CSV<textarea style="background:#101c28;color:inherit;padding:12px;border:1px solid #344859;border-radius:6px;font:inherit" name="telemetry" rows="6" maxlength="24000" placeholder="{HEADER}&#10;2026-01-01T00:00,16,120,1.5,48">{escape(telemetry)}</textarea></label>
    <p class="note">Hourly history is processed in memory. Only peak and validation summaries follow the assessment. <a class="mint" href="/handbook">Read the handbook</a></p>
    {f'<label><input type="checkbox" name="usage" value="{encode_usage(r.usage)}" checked>Keep the previous usage summary when editing</label>' if r.usage else ""}
    </details>
    <details {"open" if history else ""}><summary>Wolfeus Lakehouse AI · Forecast from monthly usage</summary>
    <p>Optional. Paste 36–240 consecutive month-end readings, oldest first. The last reading becomes current usage. InfraQ fits a linear regression and compares its 12-month forecasts against 10% growth. The better result sets the growth rate.</p>
    <label>Monthly used storage in TB (YYYY-MM,used_tb)
    <textarea style="background:#101c28;color:inherit;padding:12px;border:1px solid #344859;border-radius:6px;font:inherit" name="history" rows="6" maxlength="12000" placeholder="2023-01,40&#10;2023-02,41.2&#10;2023-03,42">{escape(history)}</textarea></label>
    <p class="note">Raw history stays in the request body and is discarded after calculation. The assessment URL contains only the resulting figures.</p></details></section>
    <section class="panel form-panel"><h2>Storage &amp; RAID sizing</h2><p>Choose sizing method, storage architecture, media and RAID. Hybrid tiers are sized independently.</p><div class="form-grid">{storage_fields}</div></section>
    <section class="panel form-panel"><h2>Backup &amp; disaster recovery</h2><p>Declare current or proposed recovery capability.</p><div class="form-grid">{recovery_fields}</div></section>
    <section class="panel form-panel"><h2>Security controls</h2><p>Declare implemented or planned controls. Unverified controls should be marked unknown.</p><div class="form-grid">{security_fields}</div></section>
    <section class="panel form-panel"><h2>Networking &amp; virtualization licensing</h2><div class="form-grid">{network_fields}</div></section>
    <section id="proposed-inputs" class="panel form-panel"><h2>Proposed configuration</h2><p>Automatic targets can be overridden to evaluate design trade-offs.</p><div class="form-grid">{proposed_fields}</div></section>
    <section id="existing-inputs" class="panel form-panel"><h2>Existing infrastructure</h2><p>Enter a common hardware profile for the existing fleet. Zero cores or RAM uses the recommended profile for that value.</p><div class="form-grid">{existing}<label>Backup system<select name="backup"><option value="0">Absent</option><option value="1" {"selected" if r.backup else ""}>Present</option></select></label></div></section>
    <p class="note">Without usage history, growth defaults to 10% over 12 months. Exchange rates use the <a class="mint" href="{FX_SOURCE}">ECB reference snapshot</a> dated {FX_DATE}. Equipment costs are illustrative.</p>{f'<p class="error">{escape(error)}</p>' if error else ""}
    <button class="button" type="submit" style="margin-top:20px">Calculate assessment →</button></form><footer>InfraQ · Developed by Wolfeus LakeHouse</footer></main></body></html>"""


def forecast_summary(query):
    params = parse_qs(query)
    if "forecast_result" not in params:
        return ""
    values = params["forecast_result"][0].split(",")
    if len(values) != 4 or values[0] not in ("ML", "Baseline"):
        return ""
    try:
        folds, error, baseline = int(values[1]), float(values[2]), float(values[3])
    except ValueError:
        return ""
    if not 1 <= folds <= 12 or not all(math.isfinite(n) and n >= 0 for n in (error, baseline)):
        return ""
    method = "Linear regression" if values[0] == "ML" else "10% fallback"
    return f"{method} selected. Mean absolute percentage error across {folds} rolling 12-month forecasts was {error:.2f}% for regression and {baseline:.2f}% for the 10% baseline."


def assessment_query(data):
    values = dict(data)
    telemetry = values.pop("telemetry", "").strip()
    if telemetry:
        values["usage"] = encode_usage(train_usage(parse_usage(telemetry)))
    history = values.pop("history", "").strip()
    values.pop("forecast_result", None)
    if history:
        series = monthly_history(history)
        result = train(series)
        values["data_tb"] = str(series[-1])
        values["growth"] = str(result.growth)
        method = "ML" if result.used_model else "Baseline"
        values["forecast_result"] = f"{method},{result.folds},{result.error:.4f},{result.baseline_error:.4f}"
    return urlencode(values)


def render(r, error="", query=""):

    a = assess(r)
    score = a["score"]
    forecast_note = forecast_summary(query)
    if r.usage:
        rows = "".join(f'<tr><td>{name}</td><td>{peak:g}</td><td>{demand:g}</td><td>{error:.2f}</td><td>{baseline:.2f}</td><td>{"Regression" if used else "Previous day"}</td></tr>' for name,(peak,demand,error,baseline,used) in zip(LABELS,r.usage))
        usage_panel = f"""<section class="panel form-panel"><h2>Server sizing from measured usage</h2>
        <p>{a["hosts"]} hosts including one spare · {a["cores"]} cores and {a["ram"]} GB RAM each · {a["gpu_nodes"]} GPU nodes</p>
        <div class="table-scroll"><table class="catalog"><tr><th>Resource</th><th>Observed peak</th><th>Sizing demand</th><th>Model MAE</th><th>Previous-day MAE</th><th>Selected</th></tr>{rows}</table></div>
        <p class="note">Mean absolute error is measured on the last 24 hours. Sizing uses the greater of the observed peak and selected next-day forecast. VM placement and GPU memory constraints also apply.</p></section>"""
    else:
        usage_panel = ""
    prediction = f'<section class="panel"><h2>Storage forecast</h2><p>{escape(forecast_note)}</p></section>' if forecast_note else ""
    sector = a["benchmark"]
    checks = "".join(f'<li>{"✓" if passed else "Gap"} · {escape(label)}</li>' for label, passed in sector["checks"].items())
    package = budget_plan(r, a)
    if package["score"] is None:
        advice = "No complete build fits this budget."
        if package["cost"] is not None:
            advice += " Lowest evaluated build " + money(package["cost"], r.currency)
    elif not package["actions"]:
        advice = "No score-improving package fits the budget."
    else:
        actions = "".join(f"<li>{escape(action)}</li>" for action in package["actions"])
        remaining = r.budget - package["cost"] * CURRENCIES[r.currency][1]
        advice = f'<b>{money(package["cost"], r.currency)} · Projected score {package["score"]}/100</b><p>Budget remaining {r.currency} {remaining:,.0f}</p><ul>{actions}</ul>'
    insights = f"""<div class="grid" id="benchmarks">
    <section class="panel"><h2>{sector["name"]} benchmark</h2><p>{sector["score"]}/100 · Illustrative planning targets</p><ul>{checks}</ul><p class="note">General business is a reference comparison. Sector selections also affect the score and network target.</p></section>
    <section class="panel"><h2>{"Build within budget" if r.project == "new" else "Best upgrades within budget"}</h2><p>Budget {r.currency} {r.budget:,.0f} · Highest projected score among evaluated packages</p>{advice}<p class="note">Illustrative prices. Upgrade packages close individual capacity, connectivity and backup gaps. Security work and licensing fees require separate quotes.</p></section></div>"""
    is_new = r.project == "new"
    usd_budget = r.budget / CURRENCIES[r.currency][1]
    designer_link = f'<a class="button" href="/designer?floors={r.floors}">Open new-build designer →</a>' if is_new else ""
    report_link = f'<a class="button secondary" href="/report.pdf?{escape(query, quote=True)}">Download PDF</a>'
    score_label = str(score)
    currency_summary = " · ".join(c + " " + money(a["estimate"], c) for c in CURRENCIES)
    rating = "Excellent" if score >= 90 else "Good" if score >= 70 else "Needs improvement" if score >= 50 else "High risk"
    metrics = [
        ("Physical hosts", str(a["configured_hosts"] if is_new else a["hosts"]), "New build · N+1 target" if is_new else f"{r.hosts} existing · {a['equivalents']:.2f} reference hosts"),
        ("Usable storage", f'{a["storage_design"]["selected"]["usable"]:g} TB', f'{a["storage"]:,} TB target · {a["forecast"]:g} TB forecast'),
        ("Network target", f'{a["network"]} GbE', "Per host uplink planning"),
        ("Estimated build" if is_new else "Estimated upgrades", money(a["estimate"], r.currency), f"Illustrative {r.currency} allowance"),
    ]
    cards = "".join(f'<article class="metric"><span>{title}</span><strong>{value}</strong><small>{note}</small></article>' for title, value, note in metrics)
    bars = "".join(f'<div class="bar-row"><span>{name} · {a["weights"][name]*100:.1f}%</span><div class="track"><div style="width:{value}%;background:{"#3ab895" if value >= 85 else "#e2ae62"}"></div></div><b>{value}</b></div>' for name, value in a["scores"].items())
    tasks = "".join(
        f'<li><div class="task-icon">{index:02}</div><div><b>{escape(item["category"])}</b>'
        f'<p>{escape(item["current"])} → {escape(item["target"])}</p><p>{escape(item["action"])}</p>'
        f'<strong class="mint">{escape(impact(item, r.currency))}</strong></div></li>'
        for index, item in enumerate(a["checklist"], 1)) or "<li>All assessed targets met.</li>"
    budget_pct = min(100, round(a["estimate"] / max(usd_budget, 1) * 100))
    budget_note = "Within planning budget" if a["estimate"] <= usd_budget else "Exceeds planning budget"
    plan = a["storage_design"]
    selected = plan["selected"]
    storage_rows = "".join(
        f'<tr class="{"selected-row" if row in plan["pools"] else ""}"><td>{row["tier"]}</td><td>{DRIVE_CATALOG[row["media"]][0]}</td><td>{row["drive_tb"]:g} TB</td><td>{row["raid"]}</td><td>{row["groups"]} × {row["group_width"]}</td><td>{row["active"]}</td><td>{row["spares"]}</td><td>{row["total"]}</td><td>{row["raw"]:g} TB</td><td>{row["usable"]:g} TB</td><td>{row["per_host"] if row["per_host"] is not None else "—"}</td></tr>'
        for row in plan["alternatives"])
    pool_summary = " + ".join(f'{p["total"]} × {p["drive_tb"]:g} TB {DRIVE_CATALOG[p["media"]][0]} ({p["raid"]})' for p in plan["pools"])
    workload_plan = a["workload_storage"]
    capacity_advice = ""
    if workload_plan:
        workload_pools = " + ".join(f'{p["total"]} × {p["drive_tb"]:g} TB {DRIVE_CATALOG[p["media"]][0]} ({p["raid"]}, {p["spares"]} hot spares)' for p in workload_plan["pools"])
        capacity_advice = f'<div class="project"><div><h3>Workload-capacity recommendation</h3><p>{workload_pools}</p><p>{workload_plan["selected"]["raw"]:g} TB raw · {workload_plan["selected"]["usable"]:g} TB usable. This alternative meets the workload capacity target.</p></div></div>'
    elif selected["usable"] < a["storage"]:
        capacity_advice = '<p class="error">The workload target cannot fit the declared internal drive bays and host count. Increase bays or hosts, or evaluate dedicated storage.</p>'
    recovery = a["recovery"]
    checks = lambda items: "".join(f'<li><span class="{"mint" if passed else "error"}">{"✓" if passed else "!"}</span> {escape(label)}</li>' for label, passed in items.items())
    recovery_section = f'<div class="grid" id="recovery"><section class="panel"><h2>Backup &amp; disaster recovery</h2><p>Full backup plus daily changes, retained with 20% free capacity; one repository copy.</p><div class="recovery"><div><small>Repository target</small><b>{recovery["repository"]:g} TB</b></div><div><small>Restore transfer estimate</small><b>{recovery["restore_hours"]:g} h</b></div><div><small>Backup interval</small><b>{recovery["interval"]:g} h</b></div></div><ul>{checks(recovery["recovery_checks"])}</ul><p class="note">Suggested topology: production → isolated backup network → backup repository → offsite immutable copy. To meet the {r.rpo:g} h RPO, schedule backups at least every {r.rpo:g} h, and target ≥ {recovery["required_mbps"]:,.0f} Mbps effective restore throughput for the {r.rto:g} h RTO. Transfer estimate excludes restart, recovery orchestration and testing overhead.</p></section><section class="panel"><h2>Security readiness</h2><p>Declared controls · {recovery["security_score"]}/100</p><ul>{checks(recovery["security"])}</ul><p class="note">Self-declared assessment; validate configuration, isolation and access controls through audit and recovery exercises. <a class="mint" href="https://www.cisa.gov/sites/default/files/2025-03/StopRansomware-Guide%20508.pdf">CISA recovery guidance</a>.</p></section></div>'
    placement = f'{a["vm_extra"]} host(s) × {a["vm_base"]+1} VMs; {a["active_hosts"]-a["vm_extra"]} host(s) × {a["vm_base"]} VMs; one spare host if at least two are configured.'
    storage_section = f"""
    <section class="panel form-panel" id="storage"><div class="sectionhead"><div><h2>RAID storage sizing</h2><p>Current data {r.data_tb:g} TB · projected {a["forecast"]:g} TB · minimum usable target {a["storage"]:g} TB at 80% utilization.</p></div><span class="tag">Recommended {plan["recommended"]}</span></div>
    <div class="metrics"><article class="metric"><span>Selected RAID</span><strong>{selected["raid"]}</strong><small>Workload suitability {plan["suitability"]}/100</small></article><article class="metric"><span>Drive configuration</span><strong>{selected["total"]} drives</strong><small>{selected["active"]} active + {selected["spares"]} hot spare(s)</small></article><article class="metric"><span>Raw capacity</span><strong>{selected["raw"]:g} TB</strong><small>Includes hot spares</small></article><article class="metric"><span>Usable capacity</span><strong>{selected["usable"]:g} TB</strong><small>Excludes parity, mirrors and spares</small></article></div>
    <p><b>Proposed:</b> {pool_summary}</p><p>Requested {plan["mode"]} capacity: {plan["request"]:g} TB · {a["storage_type"]}</p>{capacity_advice}<div class="table-scroll"><table class="catalog"><thead><tr><th>Tier</th><th>Drive medium</th><th>Drive size</th><th>RAID</th><th>Groups × width</th><th>Active drives</th><th>Hot spares</th><th>Total drives</th><th>Raw TB</th><th>Usable TB</th><th>Drives / server</th></tr></thead><tbody>{storage_rows}</tbody></table></div>
    <p class="note">Highlighted options are selected independently for each pool. Raw mode minimizes excess raw capacity; usable mode minimizes illustrative media and bay cost. Interface, form factor and endurance require model-specific validation. One dedicated hot spare per redundant group; RAID 0 has no fault tolerance or spare. Groups use up to 12 active drives. Verify controller limits, actual formatted capacity, IOPS and rebuild performance.</p></section>
    <div class="grid"><section class="panel"><h2>Network sizing</h2><p>Target {a["network"]} GbE · selected {a["uplink_name"]}</p><div class="recovery"><div><small>Switches</small><b>{a["network_switches"]}</b></div><div><small>Host links</small><b>{a["link_count"]}</b></div><div><small>Ports per switch</small><b>40 usable</b></div></div><p class="note">Illustrative port count with spare capacity reserved. Validate optics, switch fabric and storage uplinks.</p></section>
    <section class="panel"><h2>VM placement &amp; licensing</h2><p>{placement}</p><p>{a["unplaced_vms"]} unplaced VM(s) · {a["vm_capacity"]} VM(s) per host at planning utilization.</p><div class="recovery"><div><small>License units</small><b>{a["license_count"]:,}</b></div><div><small>Counting basis</small><b>{r.license_basis}</b></div></div><p class="note">Generic counting estimate only; product-specific licensing, GPU entitlements and minimums require vendor validation.</p></section></div>"""

    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>InfraQ | Infrastructure assessment</title><link rel="stylesheet" href="/style.css"></head>
<body><aside class="sidebar"><a class="brand" href="/"><span class="logo">IQ</span><span>Infra<span class="mint">Q</span><small>WOLFEUS LAKEHOUSE</small></span></a><div class="nav-label">WORKSPACE</div>
<nav><a href="/"><i>◈</i> Intake</a><a class="active" href="#overview"><i>◈</i> Assessment</a><a href="#requirements"><i>◫</i> Requirements</a><a href="#architecture"><i>⌘</i> Architecture</a><a href="#benchmarks"><i>◈</i> Benchmarks &amp; budget</a><a href="#storage"><i>▤</i> RAID sizing</a><a href="#recovery"><i>✓</i> Recovery &amp; security</a><a href="/handbook"><i>▤</i> Handbook</a><a href="/catalog"><i>▤</i> Hardware catalog</a><a href="#assessment"><i>▤</i> Assessment</a><a href="#recommendations"><i>✓</i> Recommendations</a></nav><div class="aside-footer"><span class="status-dot"></span> Wolfeus Lakehouse AI <small>v1.0 · Design workspace</small></div></aside>
<main><header><div><div class="crumb">Workspace / Infrastructure assessment</div><h1>Infrastructure overview</h1><p>Plan, evaluate and improve your data centre.</p></div><a class="button secondary" href="/?{escape(query, quote=True)}">Edit requirements ↗</a>{report_link}{designer_link}</header>
<div class="project" id="overview"><div><small>ASSESSMENT WORKSPACE</small><h2>{escape(CHOICES["project"][r.project])}</h2><p>{escape(WORKLOADS[r.workload])} · {r.floors} floor(s) · {r.vms} virtual machines · {r.data_tb:g} TB current data</p></div><div class="pill"><span class="status-dot"></span> Preliminary assessment</div></div>
<div class="metrics">{cards}</div>
<div class="grid" id="assessment"><section class="panel scoring"><div class="sectionhead"><div><h2>InfraQ score</h2><p>Readiness against the planning target</p></div><span class="tag">{rating}</span></div><div class="scorebox"><div class="ring" style="--score:{score}%"><div><strong>{score_label}</strong><small>/ 100</small></div></div><div><h3>{rating}</h3><p>{"Proposed configuration scored against workload targets, RAID suitability, redundancy, budget, recovery and security. Physical validation remains pending." if is_new else "Workload-specific capacity, redundancy and protection criteria."}</p></div></div><div class="bars">{bars}</div></section>
<section class="panel" id="architecture"><div class="sectionhead"><div><h2>Recommended architecture</h2><p>Logical connectivity · preliminary topology</p></div><span class="tag neutral">Target</span></div><div class="topology"><div class="node main-node"><b>Redundant core switches</b><small>Network fabric</small></div><div class="connector">{a["network"]} GbE</div><div class="node compute"><b>{a["configured_hosts"] if is_new else a["hosts"]} × compute hosts</b><small>{a["cores"]} cores · {a["ram"]} GB RAM each</small></div><div class="connector">Storage / backup network</div><div class="branches"><div class="node"><b>{selected["usable"]:g} TB usable</b><small>{a["storage_type"]}</small></div><div class="node"><b>{"Backup repository" if a["backup_needed"] else "No data declared"}</b><small>Isolated recovery tier</small></div></div></div><p class="note">GPU target: {a["gpu_nodes"]} node(s) · proposed {a["configured_gpu"]}, {a["gpus_per_node"]} GPU(s) per node · {a["gpu_required_gb"]} GB preliminary model memory. Validate interfaces and selected hardware.</p></section></div>
{usage_panel}{prediction}{insights}{storage_section}{recovery_section}<div class="grid lower"><section class="panel" id="recommendations"><div class="sectionhead"><div><h2>{"Design checklist" if is_new else "Upgrade checklist"}</h2><p>Current → target. Costs and score changes are estimated independently for each action.</p></div></div><ol class="tasks">{tasks}</ol></section><section class="panel"><h2>Budget &amp; recovery</h2><p>Planning estimates · ECB FX snapshot {FX_DATE}</p><p>{currency_summary}</p><div class="budget"><strong>{money(a["estimate"],r.currency)}</strong><span>/ {r.budget:,.0f} {r.currency}</span></div><div class="track"><div style="width:{budget_pct}%;background:#3ab895"></div></div><p class="mint">{budget_note}</p><div class="recovery"><div><small>Target RTO</small><b>{r.rto:g} h</b></div><div><small>Target RPO</small><b>{r.rpo:g} h</b></div><div><small>AI weights at FP16</small><b>{a["weight_memory_gb"]:g} GB</b></div></div><p class="note">Recovery objectives are inputs. Actual recovery, latency and GPU overhead require workload measurements.</p></section></div>
<section class="panel" id="requirements"><h2>Project requirements</h2><p>Review or update your project profile and workload targets.</p><a class="button secondary" href="/?{escape(query, quote=True)}">Edit requirements</a> {designer_link}</section><footer>InfraQ · Developed by Wolfeus LakeHouse <span>Engineering rules prototype · v1.0</span></footer></main></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        if url.path in ("/style.css", "/designer.css", "/designer.js", "/intake.js"):
            content_type = "text/javascript" if url.path.endswith(".js") else "text/css"
            self.reply((ROOT / url.path[1:]).read_bytes(), content_type)
        elif url.path == "/designer":
            if not self.new_project():
                self.redirect("/")
                return
            params = parse_qs(url.query)
            try:
                floors = max(1, min(100, int(params.get("floors", ["1"])[0])))
            except ValueError:
                floors = 1
            state = DESIGNS.read(floors)
            page = render_designer(state, params.get("floor", [""])[0], params.get("rack", [""])[0], target=self.design_target(state))
            self.reply(page.encode(), "text/html; charset=utf-8")
        elif url.path == "/report.pdf":
            try:
                r = parse_requirements(url.query)
                layout = None
                if "layout" in parse_qs(url.query):
                    if r.project != "new" or not self.new_project():
                        self.send_error(403)
                        return
                    layout = evaluate_layout(r, DESIGNS.read(r.floors))
                plan = layout["target"] if layout else assess(r)
                self.reply(report_pdf(r, plan, layout), "application/pdf")
            except ValueError as error:
                self.send_error(400, str(error))
        elif url.path in ("/", "/assessment"):
            try:
                r = parse_requirements(url.query)
                content = intake(r) if url.path == "/" else render(r, query=url.query)
                self.reply(content.encode(), "text/html; charset=utf-8", cookie=f"infraq_mode={r.project}; Path=/; SameSite=Strict" if url.path == "/assessment" else None, profile=base64.urlsafe_b64encode(url.query.encode()).decode() if url.path == "/assessment" else None)
            except ValueError as error:
                self.reply(intake(locals().get("r", Requirements()), str(error)).encode(), "text/html; charset=utf-8", 400)
        elif url.path == "/handbook":
            self.reply((ROOT / "handbook.html").read_bytes(), "text/html; charset=utf-8")
        elif url.path == "/catalog":
            from infraq.catalog import PROFILES
            items = "".join(f"<tr><td>{WORKLOADS[k]}</td><td>{v[0]}</td><td>{v[1]} GB</td><td>{v[3]} GbE</td><td>{money(v[2],'USD')}</td></tr>" for k,v in PROFILES.items())
            drive_rows = "".join(f'<tr><td>{name}</td><td>{", ".join(str(x) for x in sizes)} TB</td></tr>' for name,sizes,_ in DRIVE_CATALOG.values())
            sources = "".join(f'<li><a class="mint" href="{escape(url, quote=True)}">{escape(label)}</a></li>' for label,url in DRIVE_SOURCES.items())
            page = f'<html><head><title>InfraQ catalog</title><link rel="stylesheet" href="/style.css"></head><body><main><a href="/">← Project intake</a><h1>Hardware catalog</h1><p>Generic planning profiles · illustrative costs and specifications</p><table class="catalog"><tr><th>Workload</th><th>CPU cores</th><th>RAM</th><th>Network</th><th>USD allowance</th></tr>{items}</table><h2>Enterprise drive catalog</h2><p>Representative published sizes, including legacy HDDs. Verify exact model availability and controller qualification.</p><table class="catalog"><tr><th>Media</th><th>Capacities in TB</th></tr>{drive_rows}</table><h2>Manufacturer sources</h2><ul>{sources}</ul></main></body></html>'
            self.reply(page.encode(), "text/html; charset=utf-8")
        else:
            self.send_error(404)

    def design_target(self, state):
        cookies = SimpleCookie(self.headers.get("Cookie", ""))
        try:
            query = base64.urlsafe_b64decode(cookies["infraq_profile"].value).decode()
            r = parse_requirements(query)
            if r.project != "new":
                return None
            return {**evaluate_layout(r, state), "query": query, "currency": r.currency}
        except (KeyError, ValueError, UnicodeDecodeError):
            return None

    def new_project(self):
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        return "infraq_mode" in cookie and cookie["infraq_mode"].value == "new"

    def redirect(self, location):
        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def do_POST(self):
        path = urlsplit(self.path).path
        if path not in ("/designer", "/forecast"):
            self.send_error(404)
            return
        if path == "/designer" and not self.new_project():
            self.send_error(403)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_error(400)
            return
        if not 0 < length <= 65536:
            self.send_error(400)
            return
        try:
            data = {key: values[0] for key, values in parse_qs(
                self.rfile.read(length).decode(), keep_blank_values=True
            ).items()}
        except (UnicodeDecodeError, ValueError):
            self.send_error(400)
            return
        if path == "/forecast":
            try:
                query = assessment_query(data)
                parse_requirements(query)
                self.redirect("/assessment?" + query)
            except ValueError as error:
                try:
                    r = parse_requirements(urlencode({k: v for k, v in data.items() if k not in ("history", "telemetry")}))
                except ValueError:
                    r = Requirements()
                self.reply(intake(r, str(error), data.get("history", ""), data.get("telemetry", "")).encode(), "text/html; charset=utf-8", 400)
            return
        if data.get("csrf") != CSRF:
            self.send_error(403)
            return
        try:
            _, floor, rack = DESIGNS.change(data)
        except ValueError as error:
            state = DESIGNS.read()
            page = render_designer(state, data.get("floor", ""), data.get("rack", ""), str(error), target=self.design_target(state))
            self.reply(page.encode(), "text/html; charset=utf-8", 400)
            return
        self.send_response(303)
        self.send_header("Location", "/designer?" + urlencode({"floor": floor or "", "rack": rack or ""}))
        self.end_headers()

    def reply(self, body, content_type, status=200, cookie=None, profile=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if content_type == "application/pdf":
            self.send_header("Content-Disposition", 'attachment; filename="InfraQ-assessment.pdf"')
            self.send_header("Cache-Control", "no-store")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        if profile:
            self.send_header("Set-Cookie", f"infraq_profile={profile}; Path=/; SameSite=Strict")
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run InfraQ locally")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"InfraQ running at http://127.0.0.1:{server.server_port}", flush=True)
    server.serve_forever()
