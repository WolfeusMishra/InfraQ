"""Illustrative vendor-neutral profiles for preliminary planning."""

PROFILES = {
    "general": (32, 256, 12500, 10, 3),
    "database": (48, 512, 18500, 25, 1.5),
    "virtualization": (32, 256, 12500, 25, 3),
    "analytics": (64, 512, 26000, 25, 2),
    "ai": (64, 512, 26000, 100, 2),
    "hpc": (64, 512, 26000, 100, 1),
}
WORKLOADS = {
    "general": "General business applications", "database": "Database / ERP",
    "virtualization": "Virtualization / VDI", "analytics": "Analytics / data warehouse",
    "ai": "AI / machine learning", "hpc": "High-performance computing",
}
GPU_MEMORY = {"24": 24, "48": 48, "80": 80, "141": 141}
CURRENCIES = {"USD": ("$", 1), "EUR": ("€", .92), "GBP": ("£", .79), "INR": ("₹", 84)}
# Fixed illustrative conversion assumptions, editable through source and clearly disclosed.
def money(usd, currency):
    symbol, rate = CURRENCIES[currency]
    return f"{symbol}{usd * rate:,.0f}"


def connection_issue(source, target, interface):
    types = {source["type"], target["type"]}
    if interface == "Power":
        return "" if "UPS" in types and len(types) > 1 else "Power links require a UPS and another device."
    if "UPS" in types:
        return "UPS equipment supports power links in this catalog."
    if interface.endswith(" FC"):
        if not types <= {"Server", "GPU server", "Storage array", "SAN switch", "Backup appliance"}:
            return "Fibre Channel requires FC-capable servers, storage, or SAN switches."
    elif "SAN switch" in types:
        return "The generic SAN-switch profile supports Fibre Channel links."
    return ""
