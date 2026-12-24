"""Reproduce the annual Wikimedia Commons proxy evaluation."""
import csv
from itertools import accumulate
from pathlib import Path
from infraq.forecast import train


def evaluate():
    with (Path(__file__).parent.parent / "datasets" / "commons.csv").open() as source:
        rows = list(csv.DictReader(source))
    values = list(accumulate(int(row["retained_bytes"]) / 1e12 for row in rows))
    result = train(values, horizon=1, window=5)
    print(f"Annual proxy, {result.folds} rolling holdouts ending {rows[-1]['year']}")
    print(f"Mean absolute percentage error: regression {result.error:.2f}%, 10% baseline {result.baseline_error:.2f}%")
    return result


if __name__ == "__main__":
    evaluate()
