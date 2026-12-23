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

# Representative manufacturer-published capacities, decimal TB. Exact model,
# form factor, endurance and controller/backplane qualification are required.
DRIVE_CATALOG = {
    "nvme": ("Enterprise NVMe SSD", (.96, 1.6, 1.92, 3.2, 3.84, 6.4, 7.68, 12.8, 15.36, 30.72, 61.44, 122.88, 245.76), 250),
    "sas_ssd": ("Enterprise SAS SSD", (.96, 1.6, 1.92, 3.2, 3.84, 6.4, 7.68, 12.8, 15.36, 30.72), 220),
    "sata_ssd": ("Enterprise SATA SSD", (.48, .96, 1.92, 3.84, 7.68), 150),
    "nl_sas": ("Nearline SAS HDD · 7.2K RPM", (2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 24), 45),
    "sata_hdd": ("Enterprise SATA HDD · 7.2K RPM", (2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 24), 40),
    "sas_10k": ("SAS HDD · 10K RPM (legacy)", (.3, .6, 1.2, 1.8, 2.4), 100),
    "sas_15k": ("SAS HDD · 15K RPM (legacy)", (.3, .6, .9), 130),
}
DRIVE_SOURCES = {
    "KIOXIA LC9 E3.L 245.76 TB NVMe": "https://americas.kioxia.com/en-us/business/ssd/enterprise-ssd/lc9-e3l.html",
    "Seagate Exos X18 SAS and SATA HDD": "https://www.seagate.com/files/www-content/datasheets/pdfs/exos-x18-channel-DS2045-3-2102US-en_US.pdf",
    "KIOXIA enterprise NVMe and SAS SSD portfolio": "https://europe.kioxia.com/en-europe/business/ssd/enterprise-ssd.html",
    "HPE enterprise SAS SSD capacities": "https://www.hpe.com/psnow/generateDDS/HPE%20960GB%20SAS%2024G%20Read%20Intensive%20SFF%20BC%20Multi%20Vendor%20SSD%20data%20sheet-PSN1014381210PLEN.pdf",
    "HPE enterprise SATA SSD capacities": "https://buy.hpe.com/us/en/options/drives-storage/server-solid-state-drives/hpe-960gb-sata-6g-read-intensive-sff-bc-multi-vendor-ssd/p/p40498-b21",
    "Seagate Exos 7E10 SAS and SATA HDD": "https://www.seagate.com/support/internal-hard-drives/enterprise-hard-drives/exos-7e10/",
    "Seagate Exos X24 SAS and SATA HDD": "https://www.seagate.com/content/dam/seagate/en/content-fragments/products/datasheets/exos-x24/exos-x24-DS2080-2307US-en_US.pdf",
    "Seagate Exos 10E SAS HDD": "https://www.seagate.com/es/es/support/internal-hard-drives/enterprise-hard-drives/exos-10E/",
    "Seagate 15K SAS HDD": "https://www.seagate.com/www-content/datasheets/pdfs/enterprise-performance-15k-hddDS1897-1-1608US--en_US.pdf",
    "Dell PowerVault ME5 hybrid arrays": "https://www.delltechnologies.com/asset/en-us/products/storage/technical-support/dell-powervault-me5-ss.pdf.external",
}
