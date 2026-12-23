"""Rebuild both published reports from their committed policy rows without opening test data."""

import json
import tempfile
from pathlib import Path

import numpy as np

from .evaluate import interval, ratios, report, summarize
from .pipeline import POLICIES
from .synthetic import digest

PUBLISHED = {"dev": "20261223T141215Z", "test": "20261223T141426Z"}


def check_rows(rows: list[dict], names: list[str]) -> None:
    """Reject missing, duplicated, reordered or internally inconsistent records."""
    if [row["name"] for row in rows] != names:
        raise ValueError("Predictions must follow the frozen document order")
    for row in rows:
        if row["unsafe"] != bool(row["fields"] or row["defect"]):
            raise ValueError(f"{row['name']} has inconsistent unsafe label")
        if row["accepted"] == bool(row["reasons"]):
            raise ValueError(f"{row['name']} has inconsistent review reasons")
        if row["correct_link"] and not (row["high"] and row["linked"]):
            raise ValueError(f"{row['name']} has inconsistent settlement evidence")


def recompute(folder: Path, names: list[str], seed: int) -> dict:
    n = len(names)
    indices = np.random.default_rng(seed).integers(0, n, (10_000, n))
    samples = {}
    metrics = {}
    for policy in POLICIES:
        path = folder / (policy.replace(" ", "_") + ".json")
        rows = json.loads(path.read_text())
        check_rows(rows, names)
        samples[policy] = ratios(rows, indices)
        metrics[policy] = summarize(rows, samples[policy])
    for policy in POLICIES:
        metrics[policy]["paired_vs_local"] = [
            interval(a - b) for a, b in zip(samples[policy], samples["Local"], strict=True)
        ]
    return metrics


def check_published(split: str, stamp: str) -> None:
    folder = Path("reports", split, stamp)
    run = json.loads((folder / "run.json").read_text())
    manifest = Path(f"docs/{split}.json").read_bytes()
    if digest(manifest) != run["dataset"] or run["timestamp"] != stamp:
        raise ValueError(f"Run metadata changed for {split}")
    names = [name for name in json.loads(manifest) if name != "bank.csv"]
    metrics = recompute(folder, names, run["seed"])
    expected = json.loads((folder / "metrics.json").read_text())
    if metrics != expected:
        raise ValueError(f"{folder}/metrics.json disagrees with per-document records")
    with tempfile.TemporaryDirectory() as directory:
        report(Path(directory), metrics, split, len(names))
        for asset in ("report.md", "plot.svg"):
            if (folder / asset).read_bytes() != (Path(directory) / asset).read_bytes():
                raise ValueError(f"{folder}/{asset} differs from recomputed results")
    if split == "test":
        # Keep the headline tied to the local policy, including the small-sample warning.
        local = metrics["Local"]
        lo, hi = local["intervals"][0]
        readme = Path("README.md").read_text()
        required = [
            f"set of {len(names)} synthetic invoices",
            f"**{local['accepted']} for acceptance**",
            f"95% bootstrap interval {lo:.0%}–{hi:.0%}",
            f"No unsafe proposals were observed among those {local['accepted']}",
            f"**{local['upper_three']:.1%}**",
        ]
        if local["unsafe"] or any(text not in readme for text in required):
            raise ValueError("README headline does not match the local test policy")
    print(f"{split} · {len(names)} documents · {len(metrics)} policies checked")


if __name__ == "__main__":
    for split, stamp in PUBLISHED.items():
        check_published(split, stamp)
