"""Check OCR evidence coverage on the CORD v2 receipt test split. Local inference only."""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path("data/cord")
SHA256 = "51c65f1788faff392abe2a0b55b023eb23e9be551c509138eaa3a832514224e7"


def words(text):
    return Counter(re.findall(r"[^\W_]+", text.casefold()))


def coverage(truth, quotes):
    reference = words(
        " ".join(word["text"] for line in truth["valid_line"] for word in line["words"])
    )
    recognized = words(" ".join(quotes))
    total = truth["gt_parse"].get("total", {}).get("total_price")
    digits = re.sub(r"\D", "", total) if isinstance(total, str) else ""
    return {
        "annotated": reference.total(),
        "matched": (reference & recognized).total(),
        "has_total": bool(digits),
        "total_seen": bool(digits) and any(re.sub(r"\D", "", line) == digits for line in quotes),
    }


def evaluate():
    import pyarrow.parquet as pq

    from .extract import ingest

    path = ROOT / "test.parquet"
    with path.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != SHA256:
            raise ValueError("Expected the pinned CORD v2 test split")
    data = pq.ParquetFile(path)
    if data.metadata.num_rows != 100:
        raise ValueError("Expected 100 receipts")
    cache = ROOT / "records"
    cache.mkdir(exist_ok=True)
    rows = []
    for batch in data.iter_batches(batch_size=1, use_threads=False):
        index = len(rows)
        target = cache / f"{index:03d}.json"
        if not target.exists():
            example = batch.to_pylist()[0]
            try:
                doc = ingest(example["image"]["bytes"])
                quotes = [span.quote for span in doc.spans]
                error = None
            except (ValueError, RuntimeError, OSError) as exc:
                error = type(exc).__name__
                quotes = []
            result = coverage(json.loads(example["ground_truth"]), quotes)
            record = dict(index=index, error=error, **result)
            tmp = target.with_suffix(".tmp")
            tmp.write_text(json.dumps(record))
            tmp.replace(target)
        rows.append(json.loads(target.read_text()))
        if len(rows) % 10 == 0:
            print(len(rows), "receipts checked", flush=True)
    return {"sha256": SHA256, "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evaluate", action="store_true", required=True)
    parser.parse_args()
    (ROOT / "counts.json").write_text(json.dumps(evaluate(), indent=2) + "\n")
