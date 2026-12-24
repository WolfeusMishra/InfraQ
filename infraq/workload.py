"""Per-assessment resource models. Raw observations never enter saved profiles."""
from datetime import datetime, timedelta
from math import ceil, isfinite

from infraq.catalog import PROFILES

HEADER = "hour,cpu_cores,ram_gb,gpu_equivalents,vram_gb"
LABELS = ("CPU cores", "RAM GB", "GPU equivalents", "VRAM GB")


def parse_usage(text):
    rows, previous = [], None
    for line in text.splitlines():
        if not line.strip() or (not rows and line.strip().lower() == HEADER):
            continue
        parts = [item.strip() for item in line.split(",")]
        if len(parts) != 5:
            raise ValueError("Use five columns per hour: " + HEADER)
        try:
            stamp = datetime.strptime(parts[0], "%Y-%m-%dT%H:%M")
            values = tuple(float(x) for x in parts[1:])
        except ValueError:
            raise ValueError("Use YYYY-MM-DDTHH:00 followed by four numeric resource readings.") from None
        if stamp.minute or (previous and stamp - previous != timedelta(hours=1)):
            raise ValueError("Enter consecutive hourly readings in ascending UTC order.")
        if any(not isfinite(x) or not 0 <= x <= 10000000 for x in values):
            raise ValueError("Resource readings must be finite and between zero and 10 million.")
        previous = stamp
        rows.append(values)
    if not 72 <= len(rows) <= 336:
        raise ValueError("Provide 72–336 consecutive hourly readings.")
    return rows


def fit(values):
    """Least-squares autoregression with an intercept and a 24-hour lag."""
    x, y = values[:-24], values[24:]
    mean_x, mean_y = sum(x) / len(x), sum(y) / len(y)
    variance = sum((v - mean_x)**2 for v in x)
    slope = sum((a - mean_x) * (b - mean_y) for a, b in zip(x, y)) / variance if variance else 0
    return mean_y - slope * mean_x, slope


def train_usage(rows):
    # Last 24 hours held out. The same hours one day earlier form the baseline.
    results = []
    for series in zip(*rows):
        train, actual = series[:-24], series[-24:]
        intercept, slope = fit(train)
        error = sum(abs(max(0, intercept + slope*x) - y) for x, y in zip(train[-24:], actual)) / 24
        baseline = sum(abs(x-y) for x, y in zip(train[-24:], actual)) / 24
        use = error < baseline
        intercept, slope = fit(series)
        predicted = max(0, max(intercept + slope*x for x in actual)) if use else max(actual)
        peak = max(series)
        results.append((peak, min(10000000, max(peak, predicted)), error, baseline, int(use)))
    return tuple(results)


def encode_usage(results):
    return ",".join(format(x, ".10g") for row in results for x in row)


def decode_usage(value):
    try:
        numbers = [float(x) for x in value.split(",")]
    except ValueError:
        raise ValueError("Invalid resource forecast.") from None
    if len(numbers) != 20 or any(not isfinite(x) or x < 0 or x > 10**15 for x in numbers):
        raise ValueError("Invalid resource forecast.")
    rows = tuple(tuple(numbers[i:i+5]) for i in range(0, 20, 5))
    if any(peak > demand or demand > 10000000 or flag not in (0, 1)
           for peak, demand, error, baseline, flag in rows):
        raise ValueError("Invalid resource forecast.")
    return rows


def choose_server(r, overcommit):
    """Minimize fleet cost, including one spare, with integral VM placement."""
    cpu, ram = (r.usage[i][1] for i in (0, 1))
    options = []
    for cores, memory, price in sorted({p[:3] for p in PROFILES.values()}):
        slots = int(min(cores * overcommit * .75 / r.vcpu, memory * .75 / r.ram_gb))
        if not slots:
            continue
        count = 1 + max(ceil(cpu / (cores * .75)), ceil(ram / (memory * .75)), ceil(r.vms / slots))
        options.append((count * price, count, cores, memory, price, slots))
    if not options:
        raise ValueError("No catalog server can fit one VM. Reduce its resources or select a larger profile.")
    _, count, cores, memory, price, slots = min(options)
    return cores, memory, price, slots, count
