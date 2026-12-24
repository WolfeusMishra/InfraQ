"""Server-rendered floor planner and equipment inspector."""

from html import escape
from infraq.catalog import money
from infraq.checklist import impact
from urllib.parse import urlencode
from secrets import token_urlsafe

from infraq.designer import COLS, ROWS, DEVICE_TYPES, INTERFACES

CSRF = token_urlsafe(32)


def e(value):
    return escape(str(value), quote=True)


def hidden(**values):
    return "".join(f'<input type="hidden" name="{key}" value="{e(value or "")}">' for key, value in {"csrf": CSRF, **values}.items())


def select(name, choices, current="", label=None):
    options = "".join(f'<option value="{e(value)}" {"selected" if value == current else ""}>{e(text)}</option>' for value, text in choices)
    return f'<label>{e(label or name)}<select name="{name}" required>{options}</select></label>'


def field(key, label, value="", kind="text", limits=""):
    return f'<label>{e(label)}<input name="{key}" type="{kind}" value="{e(value)}" {limits} required></label>'


def form(action, body, floor, rack="", extra="", button="Save", css=""):
    return f'<form class="{css}" method="post" action="/designer">{hidden(action=action, floor=floor, rack=rack)}{extra}{body}<button class="button secondary" type="submit">{e(button)}</button></form>'


def url(floor, rack=""):
    return "/designer?" + urlencode({"floor": floor, "rack": rack})


def render_designer(state, floor_id="", rack_id="", error="", target=None):
    floors, racks, devices, links = (state[k] for k in ("floors", "racks", "devices", "links"))
    floor = next((f for f in floors if f["id"] == floor_id), floors[0])
    fid = floor["id"]
    floor_racks = [r for r in racks if r["floor"] == fid]
    rack = next((r for r in floor_racks if r["id"] == rack_id), floor_racks[0] if floor_racks else None)
    rid = rack["id"] if rack else ""
    rack_devices = [d for d in devices if d["rack"] == rid]
    floor_tabs = "".join(f'<a class="floor-tab {"selected" if f["id"] == fid else ""}" href="{url(f["id"])}">{e(f["name"])}</a>' for f in floors)
    occupied = {(r["x"], r["y"]): r for r in floor_racks}
    cells = []
    for y in range(ROWS):
        for x in range(COLS):
            item = occupied.get((x, y))
            if item:
                count = sum(d["units"] for d in devices if d["rack"] == item["id"])
                cells.append(f'<div class="floor-cell occupied"><a draggable="true" data-rack="{item["id"]}" href="{url(fid, item["id"])}" class="rack-tile {"selected" if item["id"] == rid else ""}"><span class="rack-symbol">▤</span><strong>{e(item["name"])}</strong><small>{count}/{item["units"]}U occupied</small></a></div>')
            else:
                cells.append(f'<div class="floor-cell empty" data-x="{x}" data-y="{y}"><span>+</span><small>{chr(65 + x)}{y + 1}</small></div>')
    available = next(((x, y) for y in range(ROWS) for x in range(COLS) if (x,y) not in occupied), None)
    x, y = available or (0, 0)
    position = lambda px, py: field("x", "Column (0–3)", px, "number", 'min="0" max="3"') + field("y", "Row (0–2)", py, "number", 'min="0" max="2"')
    add_rack = form("add_rack", field("name", "Rack name", f"Rack {len(racks)+1:02}") + field("units", "Rack height (U)", 42, "number", 'min="6" max="52"') + position(x,y), fid, button="Add rack") if available else '<p>Floor grid is full. Add another floor or move a rack.</p>'
    floor_tools = form("add_floor", field("name", "New floor name", f"Floor {len(floors)+1}"), fid, button="Add floor") + form("rename_floor", field("name", "Current floor name", floor["name"]), fid, rid, button="Rename floor")
    if not floor_racks and len(floors) > 1:
        floor_tools += form("delete_floor", "", fid, button="Delete empty floor")
    rack_options = [(r["id"], f'{next(f["name"] for f in floors if f["id"] == r["floor"])} / {r["name"]}') for r in racks]
    types = list(DEVICE_TYPES.items())
    type_options = [(kind, f"{kind} · typical {units}U") for kind, units in types]
    details = '<p>Select or add a rack to install equipment.</p>'
    rack_view = '<div class="no-rack">Select a rack on the floor plan.</div>'
    if rack:
        used = sum(d["units"] for d in rack_devices)
        by_u = {d["u"] + d["units"] - 1: d for d in rack_devices}
        rows = []
        u = rack["units"]
        while u >= 1:
            device = by_u.get(u)
            if device:
                rows.append(f'<a class="unit installed" style="--span:{device["units"]}" href="#device-{device["id"]}"><span>{u}U</span><strong>{e(device["name"])}</strong><small>{e(device["type"])} · {device["units"]}U</small></a>')
                u -= device["units"]
            else:
                rows.append(f'<div class="unit vacant"><span>{u}U</span></div>')
                u -= 1
        rack_view = f'<div class="rack-head"><b>{e(rack["name"])}</b><span>{used}/{rack["units"]}U occupied</span></div><div class="rack-units">{"".join(rows)}</div>'
        first_free = next((u for u in range(1, rack["units"] + 1) if not any(d["u"] <= u < d["u"] + d["units"] for d in rack_devices)), 1)
        details = f'<h3>Configure rack</h3>{form("edit_rack", field("name", "Rack name", rack["name"]) + field("units", "Height (U)", rack["units"], "number", "min=6 max=52") + select("destination", [(f["id"], f["name"]) for f in floors], fid, "Move to floor") + position(rack["x"], rack["y"]), fid, rid, button="Save rack")}'
        if not rack_devices:
            details += form("delete_rack", "", fid, rid, button="Delete empty rack")
        details += '<h3>Install equipment</h3>' + form("add_device", field("name", "Device name", "New server") + field("cores", "Server cores (0 = profile)", 0, "number", "min=0 max=1024") + field("ram_gb", "Server RAM GB (0 = profile)", 0, "number", "min=0 max=65536") + field("capacity_tb", "Usable TB (server or array)", 0, "number", "min=0 step=any") + select("type", type_options, "Server", "Equipment type") + field("u", "Starting rack unit", first_free, "number", "min=1 max=52") + field("units", "Device height (U)", 2, "number", "min=1 max=52"), fid, rid, button="Install device")
        for d in rack_devices:
            details += f'<details id="device-{d["id"]}"><summary>{e(d["name"])} · {d["u"]}U</summary>' + form("edit_device", field("name", "Device name", d["name"]) + field("cores", "Server cores (0 = profile)", d.get("cores", 0), "number", "min=0 max=1024") + field("ram_gb", "Server RAM GB (0 = profile)", d.get("ram_gb", 0), "number", "min=0 max=65536") + field("capacity_tb", "Usable TB (server or array)", d.get("capacity_tb", 0), "number", "min=0 step=any") + select("type", type_options, d["type"], "Equipment type") + select("destination", rack_options, rid, "Rack") + field("u", "Starting rack unit", d["u"], "number", "min=1 max=52") + field("units", "Device height (U)", d["units"], "number", "min=1 max=52"), fid, rid, hidden(device=d["id"]), "Save device") + form("delete_device", "", fid, rid, hidden(device=d["id"]), "Remove device & connections") + '</details>'
    device_names = {d["id"]: d["name"] for d in devices}
    device_options = [(d["id"], f'{d["name"]} · {next(r["name"] for r in racks if r["id"] == d["rack"])}') for d in devices]
    iface_options = [(i,i) for i in INTERFACES]
    link_fields = lambda l: select("source", device_options, l.get("source",""), "From") + select("target", device_options, l.get("target",""), "To") + select("interface", iface_options, l.get("interface","25G SFP28"), "Interface")
    connection_form = form("add_link", link_fields({"target": devices[1]["id"]}), fid, rid, button="Add connection", css="connection-form") if len(devices) >= 2 else '<p>Install at least two devices to connect them.</p>'
    connection_list = ""
    for l in links:
        connection_list += f'<details class="connection"><summary><span>{e(device_names[l["source"]])}</span><span class="wire">{e(l["interface"])}</span><span>{e(device_names[l["target"]])}</span></summary>{form("edit_link", link_fields(l), fid, rid, hidden(link=l["id"]), "Save connection", "connection-form")}{form("delete_link", "", fid, rid, hidden(link=l["id"]), "Remove connection")}</details>'
    if not connection_list:
        connection_list = '<p>No connections have been added.</p>'
    target_panel = ""
    if target:
        plan = target["target"]
        actions = "".join(
            f'<li><b>{e(item["category"])}</b> · {e(item["current"])} → {e(item["target"])}<p>{e(item["action"])} · {e(impact(item, target["currency"]))}</p></li>'
            for item in target["checklist"]) or "<li>All assessed targets met.</li>"
        components = "".join(f'<span>{e(key)} {value}/100 · {target["weights"][key]*100:.1f}%</span>' for key, value in target["scores"].items())
        target_panel = f"""
        <section class="panel" style="margin-bottom:16px">
          <div class="sectionhead"><div><h2>{e(target["benchmark"]["name"])} · Layout score · {target["score"]}/100</h2>
          <p>Plan {plan["score"]}/100 · Layout estimate {money(target["estimate"], target["currency"])} · Plan {money(plan["estimate"], target["currency"])}</p>
          <p>Compute {target["hosts"]}/{plan["hosts"]} · GPU {target["gpu"]}/{plan["gpu_nodes"]} · Usable storage {target["storage"]:g}/{plan["storage"]:g} TB</p></div>
          <a class="button" href="/report.pdf?layout=1&amp;{e(target["query"])}">Download PDF</a></div>
          <p>Storage counts declared usable TB. Network checks independent switch links. Costs use planning allowances.</p>
          <details><summary>Score breakdown and checklist</summary><div class="form-grid">{components}</div><ul>{actions}</ul></details>
          <a class="mint" href="/assessment?{e(target["query"])}">View workload plan ↗</a>
        </section>"""
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>InfraQ | Data centre designer</title><link rel="stylesheet" href="/style.css"><link rel="stylesheet" href="/designer.css"><script src="/designer.js" defer></script></head><body>
<aside class="sidebar"><a class="brand" href="/"><span class="logo">IQ</span><span>Infra<span class="mint">Q</span><small>WOLFEUS LAKEHOUSE</small></span></a><div class="nav-label">WORKSPACE</div><nav><a href="/"><i>◈</i> Overview</a><a class="active" href="/designer"><i>⊞</i> Designer</a><a href="/handbook"><i>▤</i> Handbook</a><a href="#connections"><i>⌘</i> Connections</a><a href="/#assessment"><i>▤</i> Assessment</a></nav><div class="aside-footer"><span class="status-dot"></span> Wolfeus Lakehouse AI <small>v1.0 · Design workspace</small></div></aside>
<main class="design-main"><header><div><div class="crumb">Workspace / Data centre designer</div><h1>Data centre designer</h1><p>Arrange floors, racks and equipment. Connect devices across your site.</p></div><span class="pill"><span class="status-dot"></span> Saved locally</span></header>
<div class="design-summary"><div><small>Floors</small><b>{len(floors)}</b></div><div><small>Racks</small><b>{len(racks)}</b></div><div><small>Devices</small><b>{len(devices)}</b></div><div><small>Connections</small><b>{len(links)}</b></div></div>
{f'<div class="panel error" role="alert">{e(error)}</div>' if error else ''}
{target_panel}<div class="design-columns"><section class="panel floor-plan"><div class="sectionhead"><div><h2>Floor plan</h2><p>Select a rack, or drag it to an empty grid position.</p></div><span class="tag neutral">4 × 3 grid</span></div><div class="floor-tabs">{floor_tabs}</div><div class="floor-grid">{"".join(cells)}</div><div class="plan-controls"><details><summary>Manage floors</summary>{floor_tools}</details><details open><summary>Add rack to {e(floor["name"])}</summary>{add_rack}</details></div><form id="drag-form" action="/designer" method="post">{hidden(action="move_rack",floor=fid,rack="", x="",y="")}</form></section>
<section class="panel elevation"><h2>Rack elevation</h2><p>Front view · Select equipment to edit</p>{rack_view}</section><section class="panel inspector"><h2>Equipment inspector</h2><p>Configure the selected rack and its devices.</p>{details}</section></div>
<section class="panel connections" id="connections"><div class="sectionhead"><div><h2>Device connectivity</h2><p>Link equipment across any floor. Generic interface compatibility is checked; port counts and distances still require validation.</p></div><span class="tag neutral">{len(links)} links</span></div>{connection_list}<h3>New connection</h3>{connection_form}</section>
<footer>InfraQ · Developed by Wolfeus LakeHouse <span>Visual design prototype · v1.0</span></footer></main></body></html>'''
