"""A single, disposable InfraQ workspace in a browser worker."""
from copy import deepcopy
from dataclasses import fields
from io import BytesIO
from urllib.parse import parse_qs, urlsplit
import xml.etree.ElementTree as ET

import app
from infraq.designer import apply, seed

LIMIT = 4 * 1024 * 1024
GROUPS = ("floors", "racks", "devices", "links")


class Workspace:
    def __init__(self):
        self.query = ""
        self.state = None

    def read(self, floors=1):
        if self.state is None:
            self.state = seed(floors)
            self.state.update(racks=[], devices=[], links=[])
        return self.state

    def change(self, data):
        updated = deepcopy(self.read())
        floor, rack = apply(updated, data)
        self.state = updated
        return updated, floor, rack

    def export(self):
        root = ET.Element("infraq", version="1")
        ET.SubElement(root, "requirements").text = self.query
        if self.state:
            for group in GROUPS:
                section = ET.SubElement(root, group)
                for item in self.state[group]:
                    ET.SubElement(section, group[:-1], {k: str(v) for k, v in item.items()})
        xml = ET.tostring(root, encoding="utf-8", xml_declaration=True)
        if len(xml) > LIMIT:
            raise ValueError("Design exceeds the 4 MB XML limit.")
        return xml

    def restore(self, xml):
        if len(xml.encode()) > LIMIT or "<!" in xml:
            raise ValueError("Use an InfraQ XML file up to 4 MB.")
        root = ET.fromstring(xml)
        if root.tag != "infraq" or root.attrib != {"version": "1"}:
            raise ValueError("Unsupported InfraQ file.")
        tags = [node.tag for node in root]
        if tags not in (["requirements"], ["requirements", *GROUPS]):
            raise ValueError("Missing or unexpected design sections.")
        if len(root[0]) or root[0].attrib:
            raise ValueError("Invalid requirements.")
        self.query = root[0].text or ""
        allowed = {f.name for f in fields(app.Requirements)} | {"forecast_result"}
        allowed.update("weight_" + key for key in app.CATEGORIES)
        params = parse_qs(self.query, keep_blank_values=True)
        if not params.keys() <= allowed or any(len(v) != 1 for v in params.values()):
            raise ValueError("Invalid project fields.")
        requirements = app.parse_requirements(self.query)
        if len(root) == 1:
            return "/assessment?" + self.query
        if requirements.project != "new":
            raise ValueError("This layout requires a new-build project.")
        self.state = {group: [] for group in GROUPS}
        ids = {}
        for section in root[1:]:
            group = section.tag
            kind = group[:-1]
            for node in section:
                data = dict(node.attrib)
                old = data.pop("id")
                if not old or old in ids or node.tag != kind or len(node):
                    raise ValueError("Invalid or duplicate design item.")
                for key in ("floor", "rack", "source", "target"):
                    if key in data:
                        data[key] = ids[data[key]]
                apply(self.state, {**data, "action": "add_" + kind})
                item = self.state[group][-1]
                if data.keys() != item.keys() - {"id"}:
                    raise ValueError("Unexpected design fields.")
                ids[old] = item["id"]
        if not self.state["floors"]:
            raise ValueError("The design needs at least one floor.")
        return "/designer"


class BrowserRequest(app.Handler):
    """Use the existing rendering and validation without opening a socket."""
    def __init__(self, project, path, body):
        self.designs = project
        self.path = path
        self.headers = {"Content-Length": str(len(body))}
        self.rfile = BytesIO(body)

    def new_project(self):
        return app.parse_requirements(self.designs.query).project == "new"

    def design_target(self, state):
        query = self.designs.query
        r = app.parse_requirements(query)
        return {**app.evaluate_layout(r, state), "query": query, "currency": r.currency}

    def redirect(self, location):
        self.path = location
        self.do_GET()

    def send_error(self, code, message=None):
        raise ValueError(message or "Unable to open this view.")

    def reply(self, body, content_type, status=200, cookie=None, profile=None):
        self.status = status
        if content_type == "application/pdf":
            self.result = ("pdf", body)
            return
        url = urlsplit(self.path)
        if status == 200 and url.path == "/assessment":
            self.designs.query = url.query
            if not self.new_project():
                self.designs.state = None
        self.result = ("html", body.decode())


workspace = Workspace()


def dispatch(path, body=None):
    global workspace
    if path == "export":
        return "xml", workspace.export()
    if path == "save":
        request = BrowserRequest(workspace, "/forecast", body.encode())
        request.do_POST()
        if request.status != 200:
            return request.result
        return "xml", workspace.export()
    if path == "/assessment" and workspace.query:
        path += "?" + workspace.query
    project = workspace
    if path == "import":
        project = Workspace()
        try:
            path = project.restore(body)
            app.render(app.parse_requirements(project.query), query=project.query)
            if project.state:
                app.evaluate_layout(app.parse_requirements(project.query), project.state)
        except (ValueError, KeyError, TypeError, ET.ParseError, OverflowError):
            raise ValueError("Invalid InfraQ XML. Your current work is intact.") from None
        body = None
    if path == "/" and project.query:
        path += "?" + project.query
    request = BrowserRequest(project, path, (body or "").encode())
    if body is None:
        request.do_GET()
    else:
        request.do_POST()
    workspace = project
    return request.result
