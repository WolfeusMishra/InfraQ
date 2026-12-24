"""Printable, dependency-free A4 report for the plan and saved layout."""
from textwrap import wrap

from infraq.optimizer import budget_plan
from infraq.catalog import WORKLOADS, DRIVE_CATALOG, money, FX_DATE


def pdf_text(value):
    # Standard PDF fonts use WinAnsi. Keep currency codes readable.
    raw = str(value).replace("₹", "INR ").encode("cp1252", errors="replace")
    return raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)").decode("latin1")


class Report:
    def __init__(self):
        self.pages = []
        self.new_page()

    def new_page(self):
        self.pages.append(["0.07 0.15 0.23 rg 0 784 595 58 re f"])
        self.text(34, 807, "InfraQ    /    Infrastructure assessment", 17, True, "1 1 1")
        self.text(400, 810, "Wolfeus LakeHouse     v0.7", 10, True, "1 1 1")
        self.text(34, 25, "Planning estimates    /    Hardware and recovery require validation", 9)
        self.text(505, 25, f"Page {len(self.pages)}", 9)
        self.y = 758

    def text(self, x, y, value, size=10, bold=False, color="0.12 0.20 0.28"):
        font = "F2" if bold else "F1"
        self.pages[-1].append(f"BT {color} rg /{font} {size} Tf {x} {y} Td ({pdf_text(value)}) Tj ET")

    def space(self, height):
        if self.y - height < 45:
            self.new_page()

    def heading(self, label):
        self.space(57)
        self.y -= 10
        self.text(34, self.y, label, 14, True, "0.02 0.38 0.33")
        self.y -= 22

    def line(self, value):
        for part in wrap(str(value), 89):
            self.space(16)
            self.text(34, self.y, part)
            self.y -= 15

    def floor(self, floor, racks):
        self.space(170)
        self.heading(floor["name"][:52])
        for y in range(3):
            for x in range(4):
                rack = next((r for r in racks if r["x"] == x and r["y"] == y), None)
                left, bottom = 34 + x * 132, self.y - 32 - y * 36
                fill = "0.81 0.93 0.90" if rack else "0.93 0.95 0.97"
                self.pages[-1].append(f"{fill} rg {left} {bottom} 128 32 re f")
                self.text(left + 5, bottom + 19, f"{chr(65+x)}{y+1}", 8, True)
                if rack:
                    self.text(left + 5, bottom + 6, rack["name"][:20], 9)
        self.y -= 114

    def rack(self, rack, devices):
        height = rack["units"] * 10
        self.space(height + 65)
        self.heading(f"{rack['name'][:48]}   /   {rack['units']}U")
        bottom = self.y - height
        for u in range(1, rack["units"] + 1):
            y = bottom + (u - 1) * 10
            self.pages[-1].append(f"0.91 0.94 0.96 rg 60 {y} 490 9 re f")
            self.text(34, y + 1, str(u), 8)
        for d in devices:
            y = bottom + (d["u"] - 1) * 10
            self.pages[-1].append(f"0.72 0.89 0.86 rg 60 {y} 490 {d['units']*10-1} re f")
            self.text(65, y + 2, f"{d['name'][:52]}   /   {d['type']}   /   {d['units']}U", 8, True)
        self.y = bottom - 12

    def finish(self):
        objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"",
                   b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
                   b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
        kids = []
        for page in self.pages:
            stream = "\n".join(page).encode("latin1")
            number = len(objects) + 1
            kids.append(f"{number} 0 R")
            objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {number+1} 0 R >>".encode())
            objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream")
        objects[1] = f"<< /Type /Pages /Count {len(kids)} /Kids [{' '.join(kids)}] >>".encode()
        result = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = [0]
        for number, obj in enumerate(objects, 1):
            offsets.append(len(result))
            result.extend(f"{number} 0 obj\n".encode() + obj + b"\nendobj\n")
        start = len(result)
        result.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
        for offset in offsets[1:]:
            result.extend(f"{offset:010d} 00000 n \n".encode())
        result.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode())
        return bytes(result)


def report_pdf(r, plan, layout=None):
    doc = Report()
    result = layout or plan
    doc.heading("Saved layout" if layout else "Workload plan")
    doc.line(f"{WORKLOADS[r.workload]}   /   {r.project.upper()}   /   InfraQ {result['score']}/100   /   Plan {plan['score']}/100")
    doc.line(f"Estimated cost {money(result['estimate'], r.currency)}   /   Budget {r.currency} {r.budget:,.0f}   /   ECB reference {FX_DATE}")
    doc.line(f"{r.vms} VMs, {r.vcpu} vCPU and {r.ram_gb} GB per VM. Data {r.data_tb:g} TB, growth {r.growth:g}%, forecast {plan['forecast']:g} TB.")
    doc.line(f"Targets: {plan['hosts']} compute hosts, {plan['gpu_nodes']} GPU nodes, {plan['storage']} TB usable, {plan['network']} GbE.")
    if layout:
        doc.line(f"Saved: {layout['hosts']} compute hosts, {layout['gpu']} GPU nodes, {layout['storage']:g} TB usable.")
    sector = result["benchmark"]
    doc.heading(sector["name"] + " benchmark")
    doc.line(f"Illustrative planning targets / {sector['score']}/100")
    for name, passed in sector["checks"].items():
        doc.line(f"{'Met' if passed else 'Gap'} / {name}")
    package = budget_plan(r, plan)
    doc.heading("Budget options for the workload plan")
    if package["actions"]:
        doc.line(f"Projected score {package['score']}/100 / {money(package['cost'], r.currency)}")
        for action in package["actions"]:
            doc.line(action)
    elif package["score"] is None:
        doc.line("No evaluated full build fits the budget.")
    else:
        doc.line("No score-improving package fits the budget.")
    doc.heading("Score breakdown")
    for name, score in result["scores"].items():
        doc.line(f"{name}    /    {score}/100    /    Weight {plan['weights'][name]*100:g}%")
    doc.heading("Planned equipment and drive quantities")
    doc.line(f"{plan['configured_hosts']} servers, {plan['cores']} cores and {plan['ram']} GB each. {plan['network_switches']} switches, {plan['link_count']} host links, {plan['uplink_name']}.")
    if plan["gpu_nodes"]:
        doc.line(f"{plan['configured_gpu']} GPU nodes, {plan['gpus_per_node']} GPUs per node, {r.gpu_memory} GB each. {r.ai_task}, {r.parameters_b:g}B parameters.")
    for pool in plan["storage_design"]["pools"]:
        doc.line(f"{pool['tier']} / {DRIVE_CATALOG[pool['media']][0]} / {pool['raid']} / {pool['total']} x {pool['drive_tb']:g} TB, including {pool['spares']} spares. {pool['usable']:g} TB usable.")
    doc.line(f"Planned license units {plan['license_count']} per {r.license_basis}. Generic counting basis.")
    doc.line(f"RTO {r.rto:g} h, RPO {r.rpo:g} h, repository target {plan['recovery']['repository']:g} TB. Transfer estimate {plan['recovery']['restore_hours']:g} h.")
    doc.heading("Action checklist")
    for category, action in result["recommendations"]:
        doc.line(f"[ ] {category} - {action}")
    if layout:
        state = layout["state"]
        doc.heading("Saved equipment inventory")
        for kind, count in sorted(layout["counts"].items()):
            doc.line(f"{count} x {kind}")
        doc.line(f"{len(state['racks'])} racks, {len(state['links'])} connections. Capacity from declared usable TB.")
        devices = {d["id"]: d for d in state["devices"]}
        doc.heading("Connection matrix")
        for link in state["links"]:
            a, b = devices[link["source"]], devices[link["target"]]
            doc.line(f"{a['name']} ({a['id']})  /  {link['interface']}  /  {b['name']} ({b['id']})")
        if not state["links"]:
            doc.line("No connections saved.")
        for floor in state["floors"]:
            racks = [rack for rack in state["racks"] if rack["floor"] == floor["id"]]
            doc.floor(floor, racks)
            for rack in racks:
                installed = [d for d in devices.values() if d["rack"] == rack["id"]]
                doc.rack(rack, installed)
                for d in installed:
                    doc.line(f"{d['id']} / {d['name']} / {d['type']} / U{d['u']} / {d.get('capacity_tb', 0):g} TB declared")
    return doc.finish()
