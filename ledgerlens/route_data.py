"""Recreate the routing cohort independently of the original settlement experiment."""

import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from .extract import ingest
from .synthetic import build, digest

ROOT = Path("reports/routing")
COHORT = ROOT / "cohort.json"
# New values and document bytes. Both sets reuse known synthetic layout families.
SPLITS = {"dev": (20, 824571), "test": (100, 824572)}


def generate():
    output = {"samples": [], "banks": {}}
    original = {
        pair[0]
        for split in SPLITS
        for name, pair in json.loads(Path(f"docs/{split}.json").read_text()).items()
        if name != "bank.csv"
    }
    with TemporaryDirectory() as name:
        root = Path(name)
        for split, (size, seed) in SPLITS.items():
            files = build(split, root, n=size, seed=seed)
            folder = root / split
            with (folder / "bank.csv").open() as f:
                output["banks"][split] = list(csv.DictReader(f))
            for filename in sorted(set(files) - {"bank.csv"}):
                path = folder / filename
                raw = path.read_bytes()
                if digest(raw) in original:
                    raise ValueError("Duplicate document from an earlier experiment")
                start = monotonic()
                doc = ingest(raw)
                seconds = monotonic() - start
                output["samples"].append(
                    dict(
                        id=f"{split}-{path.stem}",
                        document=doc.model_dump(mode="json"),
                        label=json.loads(path.with_suffix(".json").read_text()),
                        read_seconds=round(seconds, 5),
                    )
                )
    return output


if __name__ == "__main__":
    # Snapshot OCR once. A regenerated copy may differ in timing or OCR confidence.
    target = Path("data/routing/replica.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(generate(), separators=(",", ":")) + "\n")
    print(target, digest(target.read_bytes()))
