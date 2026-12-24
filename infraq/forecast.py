"""Train a least-squares trend on one storage series and backtest chronologically."""
from dataclasses import dataclass
from math import isfinite
import re

DEFAULT_GROWTH = 10.0


@dataclass(frozen=True)
class Forecast:
    growth: float
    model_growth: float
    error: float
    baseline_error: float
    folds: int
    used_model: bool


def monthly_history(text):
    values = []
    previous = None
    for line in text.splitlines():
        if not line.strip():
            continue
        row = line.strip().split(",")
        if row == ["month", "used_tb"] and not values:
            continue
        if len(row) != 2 or not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", row[0].strip()):
            raise ValueError("Use one YYYY-MM,used_tb reading per line.")
        year, month = map(int, row[0].split("-"))
        index = year * 12 + month
        if previous is not None and index != previous + 1:
            raise ValueError("Use consecutive months in ascending order, without duplicates.")
        previous = index
        try:
            value = float(row[1])
        except ValueError:
            raise ValueError("Enter numeric used storage in TB.") from None
        if not isfinite(value) or not 0 < value <= 10000000:
            raise ValueError("Each monthly reading must be positive and at most 10 million TB.")
        values.append(value)
    if not 36 <= len(values) <= 240:
        raise ValueError("Provide 36 to 240 consecutive monthly readings.")
    return values


def predict(history, horizon):
    # Least-squares slope with an intercept. Anchor the forecast to the latest
    # observed level and disallow shrinkage of the provisioned capacity.
    n = len(history)
    centre = (n - 1) / 2
    slope = sum((i - centre) * value for i, value in enumerate(history)) / (n * (n*n - 1) / 12)
    return history[-1] + max(0, slope) * horizon


def train(values, horizon=12, window=12):
    if len(values) < window + horizon or window < 2 or horizon < 1:
        raise ValueError("Insufficient history for a chronological holdout.")
    if any(not isfinite(v) or v <= 0 for v in values):
        raise ValueError("Storage history must contain positive finite values.")
    end = len(values) - horizon
    origins = range(max(window, end - 11), end + 1)
    errors, baseline = [], []
    for origin in origins:
        known = values[origin-window:origin]
        actual = values[origin+horizon-1]
        errors.append(abs(predict(known, horizon) - actual) / actual)
        baseline.append(abs(known[-1] * 1.1 - actual) / actual)
    error = 100 * sum(errors) / len(errors)
    baseline_error = 100 * sum(baseline) / len(baseline)
    model_growth = (predict(values[-window:], horizon) / values[-1] - 1) * 100
    use = error < baseline_error and model_growth <= 10000
    return Forecast(model_growth if use else DEFAULT_GROWTH, model_growth,
                    error, baseline_error, len(errors), use)
