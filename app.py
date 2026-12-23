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
from infraq.catalog import CURRENCIES, WORKLOADS, GPU_MEMORY, money

from infraq.engine import Requirements, assess
from infraq.designer import DesignStore
from infraq.designer_view import CSRF, render_designer

ROOT = Path(__file__).resolve().parent
DESIGNS = DesignStore(ROOT / ".infraq" / "new-design.json", blank=True)
LIMITS = {
    "vms": (1, 100000), "vcpu": (1, 256), "ram_gb": (1, 65536),
    "data_tb": (0, 10000000), "growth": (0, 10000), "hosts": (0, 100000),
    "storage_tb": (0, 10000000), "network_gbps": (0, 1600),
    "floors": (1, 100), "rto": (.01, 8760), "rpo": (.01, 8760),
    "parameters_b": (0, 10000), "budget": (0, 1000000000),
    "gpus_per_node": (2, 16), "existing_gpu_nodes": (0, 10000), "existing_gpus_per_node": (1, 16), "existing_gpu_memory": (1, 512),
}


CHOICES = {
    "project": {"upgrade": "Existing data centre / upgrade", "new": "Brand-new data centre"},
    "workload": WORKLOADS,
    "ai": {"no": "Conventional data centre", "yes": "AI data centre / AI workloads"},
    "cluster": {"no": "Standalone GPU nodes", "yes": "Multi-GPU cluster"},
    "ai_task": {"inference": "Inference", "training": "Training"},
    "gpu_memory": {key: f"{value} GB per GPU" for key, value in GPU_MEMORY.items()},
    "currency": {key: key for key in CURRENCIES},
}

def parse_requirements(query):
    default = Requirements()
    params = parse_qs(query, keep_blank_values=True)
    values = {}
    for field in fields(default):
        name = field.name
        original = getattr(default, name)
        if name == "backup":
            values[name] = params.get(name, ["0"])[0] == "1"
        elif name in CHOICES and name in params:
            if params[name][0] not in CHOICES[name]:
                raise ValueError(f"Choose a valid {name}.")
            values[name] = params[name][0]
        elif name in params:
            try:
                value = type(original)(params[name][0])
                low, high = LIMITS[name]
                if not math.isfinite(value) or not low <= value <= high:
                    raise ValueError(name)
                values[name] = value
            except ValueError:
                raise ValueError(f"Enter a valid value for {name.replace('_', ' ')}.")
    return Requirements(**values)


def input_field(name, label, value, hint=""):
    low, high = LIMITS[name]
    step = "1" if isinstance(value, int) else "any"
    return f'<label>{label}<input type="number" name="{name}" value="{value:g}" min="{low}" max="{high}" step="{step}" required><small>{hint}</small></label>'


def dropdown(name, label, value):
    options = "".join(f'<option value="{key}" {"selected" if key == value else ""}>{escape(text)}</option>' for key, text in CHOICES[name].items())
    return f'<label>{label}<select name="{name}">{options}</select></label>'


def intake(r, error=""):
    profile = "".join(dropdown(n, label, getattr(r, n)) for n, label in [
        ("project", "Project type"), ("workload", "Primary workload"),
        ("ai", "Data centre type"), ("currency", "Cost currency")])
    ai_fields = "".join(dropdown(n, label, getattr(r, n)) for n, label in [
        ("cluster", "GPU deployment"), ("ai_task", "AI workload"), ("gpu_memory", "Target GPU memory")])
    ai_fields += input_field("parameters_b", "Model parameters (billions)", r.parameters_b)
    ai_fields += input_field("gpus_per_node", "GPUs per cluster node", r.gpus_per_node)
    existing = "".join(input_field(n, label, getattr(r,n)) for n,label in [
        ("hosts","Existing hosts"),("storage_tb","Existing usable storage (TB)"),
        ("network_gbps","Existing network (Gbps)"),("existing_gpu_nodes","Existing GPU nodes"),
        ("existing_gpus_per_node","Existing GPUs per node"),("existing_gpu_memory","Existing GPU memory (GB per GPU)")])
    target = "".join(input_field(n,label,getattr(r,n)) for n,label in [
        ("vms","Virtual machines"),("vcpu","vCPU per VM"),("ram_gb","RAM per VM (GB)"),
        ("data_tb","Current or expected data (TB)"),("growth","Data growth (%)"),
        ("floors","Number of floors"),("rto","RTO (hours)"),("rpo","RPO (hours)"),("budget","Budget in selected currency")])
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>InfraQ | Project intake</title><link rel="stylesheet" href="/style.css"><script src="/intake.js" defer></script></head><body>
    <aside class="sidebar"><a class="brand" href="/"><span class="logo">IQ</span><span>Infra<span class="mint">Q</span><small>WOLFEUS LAKEHOUSE</small></span></a><div class="nav-label">WORKSPACE</div><nav><a class="active" href="/"><i>◈</i> Project intake</a><a href="/catalog"><i>▤</i> Hardware catalog</a></nav><div class="aside-footer">Wolfeus Lakehouse AI <small>v0.3 · Planning workspace</small></div></aside>
    <main><header><div><div class="crumb">Workspace / Project intake</div><h1>Plan your infrastructure</h1><p>Tell us about the project and workload to calculate an appropriate architecture.</p></div></header>
    <form method="get" action="/assessment"><section class="panel"><h2>Project profile</h2><div class="form-grid">{profile}</div></section>
    <section id="ai-inputs" class="panel form-panel"><h2>AI &amp; GPU requirements</h2><p>Preliminary model sizing and GPU topology.</p><div class="form-grid">{ai_fields}</div></section>
    <section class="panel form-panel"><h2>Workload &amp; recovery targets</h2><div class="form-grid">{target}</div></section>
    <section id="existing-inputs" class="panel form-panel"><h2>Existing infrastructure</h2><div class="form-grid">{existing}<label>Backup system<select name="backup"><option value="0">Absent</option><option value="1" {"selected" if r.backup else ""}>Present</option></select></label></div></section>
    <p class="note">Growth defaults to 110% for one planning period. Estimates use illustrative fixed FX assumptions: 1 USD = 0.92 EUR, 0.79 GBP, 84 INR.</p>{f'<p class="error">{escape(error)}</p>' if error else ""}
    <button class="button" type="submit" style="margin-top:20px">Calculate assessment →</button></form><footer>InfraQ · Developed by Wolfeus LakeHouse</footer></main></body></html>"""


def render(r, error="", query=""):

    a = assess(r)
    score = a["score"]
    is_new = r.project == "new"
    score = score if score is not None else 0
    usd_budget = r.budget / CURRENCIES[r.currency][1]
    designer_link = f'<a class="button" href="/designer?floors={r.floors}">Open new-build designer →</a>' if is_new else ""
    score_label = "—" if is_new else str(score)
    currency_summary = " · ".join(c + " " + money(a["estimate"], c) for c in CURRENCIES)
    rating = "Design target" if is_new else "Excellent" if score >= 90 else "Good" if score >= 70 else "Needs improvement" if score >= 50 else "High risk"
    metrics = [
        ("Physical hosts", str(a["hosts"]), "New build · N+1 target" if is_new else f"{r.hosts} existing · N+1 target"),
        ("Usable storage", f'{a["storage"]:,} TB', f'{a["forecast"]:g} TB forecast'),
        ("Network target", f'{a["network"]} GbE', "Per host uplink planning"),
        ("Estimated build" if is_new else "Estimated upgrades", money(a["estimate"], r.currency), f"Illustrative {r.currency} allowance"),
    ]
    cards = "".join(f'<article class="metric"><span>{title}</span><strong>{value}</strong><small>{note}</small></article>' for title, value, note in metrics)
    bars = "".join(f'<div class="bar-row"><span>{name}</span><div class="track"><div style="width:{value}%;background:{"#3ab895" if value >= 85 else "#e2ae62"}"></div></div><b>{value}</b></div>' for name, value in a["scores"].items())
    tasks = "".join(f'<li><div class="task-icon">{index:02}</div><div><b>{category}</b><p>{description}</p></div></li>' for index, (category, description) in enumerate(a["recommendations"], 1))
    budget_pct = min(100, round(a["estimate"] / max(usd_budget, 1) * 100))
    budget_note = "Within planning budget" if a["estimate"] <= usd_budget else "Exceeds planning budget"
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>InfraQ | Infrastructure assessment</title><link rel="stylesheet" href="/style.css"></head>
<body><aside class="sidebar"><a class="brand" href="/"><span class="logo">IQ</span><span>Infra<span class="mint">Q</span><small>WOLFEUS LAKEHOUSE</small></span></a><div class="nav-label">WORKSPACE</div>
<nav><a href="/"><i>◈</i> Intake</a><a class="active" href="#overview"><i>◈</i> Assessment</a><a href="#requirements"><i>◫</i> Requirements</a><a href="#architecture"><i>⌘</i> Architecture</a><a href="/catalog"><i>▤</i> Hardware catalog</a><a href="#assessment"><i>▤</i> Assessment</a><a href="#recommendations"><i>✓</i> Recommendations</a></nav><div class="aside-footer"><span class="status-dot"></span> Wolfeus Lakehouse AI <small>v0.3 · Design workspace</small></div></aside>
<main><header><div><div class="crumb">Workspace / Infrastructure assessment</div><h1>Infrastructure overview</h1><p>Plan, evaluate and improve your data centre.</p></div><a class="button secondary" href="/?{escape(query, quote=True)}">Edit requirements ↗</a>{designer_link}</header>
<div class="project" id="overview"><div><small>ASSESSMENT WORKSPACE</small><h2>{escape(CHOICES["project"][r.project])}</h2><p>{escape(WORKLOADS[r.workload])} · {r.floors} floor(s) · {r.vms} virtual machines · {r.data_tb:g} TB current data</p></div><div class="pill"><span class="status-dot"></span> Preliminary assessment</div></div>
<div class="metrics">{cards}</div>
<div class="grid" id="assessment"><section class="panel scoring"><div class="sectionhead"><div><h2>InfraQ score</h2><p>Readiness against the planning target</p></div><span class="tag">{rating}</span></div><div class="scorebox"><div class="ring" style="--score:{score}%"><div><strong>{score_label}</strong><small>{"Awaiting inventory" if is_new else "/ 100"}</small></div></div><div><h3>{rating}</h3><p>{"New construction has no existing infrastructure to rate. Build the target design first." if is_new else "Workload-specific capacity, redundancy and protection criteria."}</p></div></div><div class="bars">{bars if not is_new else "Target benchmark: 100/100 after inventory validation."}</div></section>
<section class="panel" id="architecture"><div class="sectionhead"><div><h2>Recommended architecture</h2><p>Logical connectivity · preliminary topology</p></div><span class="tag neutral">Target</span></div><div class="topology"><div class="node main-node"><b>Redundant core switches</b><small>Network fabric</small></div><div class="connector">{a["network"]} GbE</div><div class="node compute"><b>{a["hosts"]} × compute hosts</b><small>{a["cores"]} cores · {a["ram"]} GB RAM each</small></div><div class="connector">Storage / backup network</div><div class="branches"><div class="node"><b>{a["storage"]} TB usable</b><small>{a["storage_type"]}</small></div><div class="node"><b>{"Backup repository" if a["backup_needed"] else "No data declared"}</b><small>Isolated recovery tier</small></div></div></div><p class="note">GPU target: {a["gpu_nodes"]} node(s), {a["gpus_per_node"]} GPU(s) per node · {a["gpu_required_gb"]} GB preliminary model memory. Validate interfaces and selected hardware.</p></section></div>
<div class="grid lower"><section class="panel" id="recommendations"><div class="sectionhead"><div><h2>Upgrade checklist</h2><p>Actions to close the capacity and protection gaps</p></div></div><ol class="tasks">{tasks}</ol></section><section class="panel"><h2>Budget &amp; recovery</h2><p>Planning estimates · fixed illustrative exchange rates</p><p>{currency_summary}</p><div class="budget"><strong>{money(a["estimate"],r.currency)}</strong><span>/ {r.budget:,.0f} {r.currency}</span></div><div class="track"><div style="width:{budget_pct}%;background:#3ab895"></div></div><p class="mint">{budget_note}</p><div class="recovery"><div><small>Target RTO</small><b>{r.rto:g} h</b></div><div><small>Target RPO</small><b>{r.rpo:g} h</b></div><div><small>AI weights at FP16</small><b>{a["weight_memory_gb"]:g} GB</b></div></div><p class="note">Recovery objectives are inputs. Actual recovery, latency and GPU overhead require workload measurements.</p></section></div>
<section class="panel" id="requirements"><h2>Project requirements</h2><p>Review or update your project profile and workload targets.</p><a class="button secondary" href="/?{escape(query, quote=True)}">Edit requirements</a> {designer_link}</section><footer>InfraQ · Developed by Wolfeus LakeHouse <span>Engineering rules prototype · v0.3</span></footer></main></body></html>"""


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
            page = render_designer(state, params.get("floor", [""])[0], params.get("rack", [""])[0], target=self.design_target())
            self.reply(page.encode(), "text/html; charset=utf-8")
        elif url.path in ("/", "/assessment"):
            try:
                r = parse_requirements(url.query)
                content = intake(r) if url.path == "/" else render(r, query=url.query)
                self.reply(content.encode(), "text/html; charset=utf-8", cookie=f"infraq_mode={r.project}; Path=/; SameSite=Strict" if url.path == "/assessment" else None, profile=base64.urlsafe_b64encode(url.query.encode()).decode() if url.path == "/assessment" else None)
            except ValueError as error:
                self.reply(intake(Requirements(), str(error)).encode(), "text/html; charset=utf-8", 400)
        elif url.path == "/catalog":
            from infraq.catalog import PROFILES
            items = "".join(f"<tr><td>{WORKLOADS[k]}</td><td>{v[0]}</td><td>{v[1]} GB</td><td>{v[3]} GbE</td><td>{money(v[2],'USD')}</td></tr>" for k,v in PROFILES.items())
            page = f'<html><head><title>InfraQ catalog</title><link rel="stylesheet" href="/style.css"></head><body><main><a href="/">← Project intake</a><h1>Hardware catalog</h1><p>Generic planning profiles · illustrative costs and specifications</p><table class="catalog"><tr><th>Workload</th><th>CPU cores</th><th>RAM</th><th>Network</th><th>USD allowance</th></tr>{items}</table></main></body></html>'
            self.reply(page.encode(), "text/html; charset=utf-8")
        else:
            self.send_error(404)

    def design_target(self):
        cookies = SimpleCookie(self.headers.get("Cookie", ""))
        try:
            query = base64.urlsafe_b64decode(cookies["infraq_profile"].value).decode()
            return {**assess(parse_requirements(query)), "query": query}
        except (KeyError, ValueError, UnicodeDecodeError):
            return None

    def new_project(self):
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        return "infraq_mode" in cookie and cookie["infraq_mode"].value == "new"

    def redirect(self, location):
        self.send_response(303)
        self.send_header("Location", location)
        self.end_headers()

    def do_POST(self):
        if urlsplit(self.path).path != "/designer":
            self.send_error(404)
            return
        if not self.new_project():
            self.send_error(403)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_error(400)
            return
        if not 0 < length <= 32768:
            self.send_error(400)
            return
        try:
            data = {key: values[0] for key, values in parse_qs(
                self.rfile.read(length).decode(), keep_blank_values=True
            ).items()}
        except (UnicodeDecodeError, ValueError):
            self.send_error(400)
            return
        if data.get("csrf") != CSRF:
            self.send_error(403)
            return
        try:
            _, floor, rack = DESIGNS.change(data)
        except ValueError as error:
            page = render_designer(DESIGNS.read(), data.get("floor", ""), data.get("rack", ""), str(error), target=self.design_target())
            self.reply(page.encode(), "text/html; charset=utf-8", 400)
            return
        self.send_response(303)
        self.send_header("Location", "/designer?" + urlencode({"floor": floor or "", "rack": rack or ""}))
        self.end_headers()

    def reply(self, body, content_type, status=200, cookie=None, profile=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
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
