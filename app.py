"""InfraQ's dependency-free initial Python web application."""

from dataclasses import fields
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit, urlencode
import argparse
import math

from infraq.engine import Requirements, assess
from infraq.designer import DesignStore
from infraq.designer_view import CSRF, render_designer

ROOT = Path(__file__).resolve().parent
DESIGNS = DesignStore(ROOT / ".infraq" / "design.json")
LIMITS = {
    "vms": (1, 100000), "vcpu": (1, 256), "ram_gb": (1, 65536),
    "data_tb": (0, 10000000), "growth": (0, 10000), "hosts": (1, 100000),
    "storage_tb": (0, 10000000), "network_gbps": (1, 1600),
    "floors": (1, 100), "rto": (.01, 8760), "rpo": (.01, 8760),
    "parameters_b": (0, 10000), "budget": (0, 1000000000),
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


def render(r, error=""):
    a = assess(r)
    score = a["score"]
    rating = "Excellent" if score >= 90 else "Good" if score >= 70 else "Needs improvement" if score >= 50 else "High risk"
    metrics = [
        ("Physical hosts", str(a["hosts"]), f"{r.hosts} existing · N+1 target"),
        ("Usable storage", f'{a["storage"]:,} TB', f'{a["forecast"]:g} TB forecast'),
        ("Network target", f'{a["network"]} GbE', "Per host uplink planning"),
        ("Estimated upgrades", f'${a["estimate"]:,}', "Illustrative USD allowance"),
    ]
    cards = "".join(f'<article class="metric"><span>{title}</span><strong>{value}</strong><small>{note}</small></article>' for title, value, note in metrics)
    bars = "".join(f'<div class="bar-row"><span>{name}</span><div class="track"><div style="width:{value}%;background:{"#3ab895" if value >= 85 else "#e2ae62"}"></div></div><b>{value}</b></div>' for name, value in a["scores"].items())
    tasks = "".join(f'<li><div class="task-icon">{index:02}</div><div><b>{category}</b><p>{description}</p></div></li>' for index, (category, description) in enumerate(a["recommendations"], 1))
    inputs = "".join(input_field(name, label, getattr(r, name), hint) for name, label, hint in [
        ("vms", "Virtual machines", ""), ("vcpu", "vCPU per VM", ""), ("ram_gb", "RAM per VM (GB)", ""),
        ("data_tb", "Current data (TB)", ""), ("growth", "Growth rate (%)", "Default 110% over one planning period"),
        ("hosts", "Existing physical hosts", ""), ("storage_tb", "Existing usable storage (TB)", ""),
        ("network_gbps", "Existing network (Gbps)", ""), ("floors", "Data centre floors", ""),
        ("rto", "Target RTO (hours)", ""), ("rpo", "Target RPO (hours)", ""),
        ("parameters_b", "AI model parameters (billions)", "0 for no model"), ("budget", "Upgrade budget (USD)", ""),
    ])
    budget_pct = min(100, round(a["estimate"] / max(r.budget, 1) * 100))
    budget_note = "Within planning budget" if a["estimate"] <= r.budget else "Exceeds planning budget"
    checked = 'selected' if r.backup else ''
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>InfraQ | Infrastructure assessment</title><link rel="stylesheet" href="/style.css"></head>
<body><aside class="sidebar"><a class="brand" href="/"><span class="logo">IQ</span><span>Infra<span class="mint">Q</span><small>WOLFEUS LAKEHOUSE</small></span></a><div class="nav-label">WORKSPACE</div>
<nav><a class="active" href="#overview"><i>◈</i> Overview</a><a href="/designer?floors={r.floors}"><i>⊞</i> Designer</a><a href="#requirements"><i>◫</i> Requirements</a><a href="#architecture"><i>⌘</i> Architecture</a><a href="#assessment"><i>▤</i> Assessment</a><a href="#recommendations"><i>✓</i> Recommendations</a></nav><div class="aside-footer"><span class="status-dot"></span> Wolfeus Lakehouse AI <small>v0.2 · Design workspace</small></div></aside>
<main><header><div><div class="crumb">Workspace / Infrastructure assessment</div><h1>Infrastructure overview</h1><p>Plan, evaluate and improve your data centre.</p></div><a class="button secondary" href="#requirements">Edit requirements ↗</a></header>
<div class="project" id="overview"><div><small>ASSESSMENT WORKSPACE</small><h2>Data centre design</h2><p>{r.floors} floor(s) · {r.vms} virtual machines · {r.data_tb:g} TB current data</p></div><div class="pill"><span class="status-dot"></span> Preliminary assessment</div></div>
<div class="metrics">{cards}</div>
<div class="grid" id="assessment"><section class="panel scoring"><div class="sectionhead"><div><h2>InfraQ score</h2><p>Readiness against the planning target</p></div><span class="tag">{rating}</span></div><div class="scorebox"><div class="ring" style="--score:{score}%"><div><strong>{score}</strong><small> / 100</small></div></div><div><h3>{rating}</h3><p>Capacity, redundancy and protection evaluated using preliminary engineering rules.</p></div></div><div class="bars">{bars}</div></section>
<section class="panel" id="architecture"><div class="sectionhead"><div><h2>Recommended architecture</h2><p>Logical connectivity · preliminary topology</p></div><span class="tag neutral">Target</span></div><div class="topology"><div class="node main-node"><b>Redundant core switches</b><small>Network fabric</small></div><div class="connector">{a["network"]} GbE</div><div class="node compute"><b>{a["hosts"]} × compute hosts</b><small>32 cores · 256 GB RAM each</small></div><div class="connector">Storage / backup network</div><div class="branches"><div class="node"><b>{a["storage"]} TB usable</b><small>{a["storage_type"]}</small></div><div class="node"><b>{"Backup repository" if a["backup_needed"] else "No data declared"}</b><small>Isolated recovery tier</small></div></div></div><p class="note">Validate interface, storage protocol and redundancy with the selected hardware.</p></section></div>
<div class="grid lower"><section class="panel" id="recommendations"><div class="sectionhead"><div><h2>Upgrade checklist</h2><p>Actions to close the capacity and protection gaps</p></div></div><ol class="tasks">{tasks}</ol></section><section class="panel"><h2>Budget &amp; recovery</h2><p>Planning estimates</p><div class="budget"><strong>${a["estimate"]:,}</strong><span>/ ${r.budget:,.0f}</span></div><div class="track"><div style="width:{budget_pct}%;background:#3ab895"></div></div><p class="mint">{budget_note}</p><div class="recovery"><div><small>Target RTO</small><b>{r.rto:g} h</b></div><div><small>Target RPO</small><b>{r.rpo:g} h</b></div><div><small>AI weights at FP16</small><b>{a["weight_memory_gb"]:g} GB</b></div></div><p class="note">Recovery objectives are inputs. Actual recovery, latency and GPU overhead require workload measurements.</p></section></div>
<section class="panel form-panel" id="requirements"><div class="sectionhead"><div><h2>Infrastructure requirements</h2><p>Adjust your inputs to recalculate the assessment.</p></div><a href="/" class="reset">Reset example</a></div>{f'<p class="error">{escape(error)}</p>' if error else ''}<form action="/" method="get"><div class="form-grid">{inputs}<label>Backup system<select name="backup"><option value="0">Absent</option><option value="1" {checked}>Present</option></select></label></div><button class="button" type="submit">Run assessment →</button></form></section>
<footer>InfraQ · Developed by Wolfeus LakeHouse <span>Engineering rules prototype · v0.2</span></footer></main></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        if url.path in ("/style.css", "/designer.css", "/designer.js"):
            content_type = "text/javascript" if url.path.endswith(".js") else "text/css"
            self.reply((ROOT / url.path[1:]).read_bytes(), content_type)
        elif url.path == "/designer":
            params = parse_qs(url.query)
            try:
                floors = max(1, min(100, int(params.get("floors", ["1"])[0])))
            except ValueError:
                floors = 1
            state = DESIGNS.read(floors)
            page = render_designer(state, params.get("floor", [""])[0], params.get("rack", [""])[0])
            self.reply(page.encode(), "text/html; charset=utf-8")
        elif url.path == "/":
            try:
                content = render(parse_requirements(url.query))
                self.reply(content.encode(), "text/html; charset=utf-8")
            except ValueError as error:
                self.reply(render(Requirements(), str(error)).encode(), "text/html; charset=utf-8", 400)
        else:
            self.send_error(404)

    def do_POST(self):
        if urlsplit(self.path).path != "/designer":
            self.send_error(404)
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
            page = render_designer(DESIGNS.read(), data.get("floor", ""), data.get("rack", ""), str(error))
            self.reply(page.encode(), "text/html; charset=utf-8", 400)
            return
        self.send_response(303)
        self.send_header("Location", "/designer?" + urlencode({"floor": floor or "", "rack": rack or ""}))
        self.end_headers()

    def reply(self, body, content_type, status=200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run InfraQ locally")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"InfraQ running at http://127.0.0.1:{server.server_port}", flush=True)
    server.serve_forever()
