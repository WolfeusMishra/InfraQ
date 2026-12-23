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
# ECB reference rates, 23 December 2026, quoted per EUR.
FX_DATE = "2026-12-23"
FX_SOURCE = "https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html"
CURRENCIES = {"USD": ("$", 1), "EUR": ("€", 1/1.0678), "GBP": ("£", .83670/1.0678), "INR": ("₹", 99.1450/1.0678)}
# Dated reference snapshot; local procurement prices remain illustrative.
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
