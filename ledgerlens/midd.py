"""Local, leave-one-layout-out token extraction on the public MIDD corpus."""

import argparse
import csv
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from sklearn.ensemble import ExtraTreesClassifier

ROOT = Path("data/midd/IOB")
FIELDS = ("INV_NO", "INV_DT", "SUPP_G", "GT_AMT")
TAGS = ["O"] + [f"{prefix}-{field}" for field in FIELDS for prefix in ("B", "I")]
KEYWORDS = {
    "invoice": 1,
    "bill": 1,
    "inv": 1,
    "number": 2,
    "no": 2,
    "date": 3,
    "dated": 3,
    "gst": 4,
    "gstin": 4,
    "supplier": 5,
    "seller": 5,
    "buyer": 6,
    "customer": 6,
    "total": 7,
    "grand": 7,
    "amount": 8,
    "payable": 8,
    "tax": 9,
    "order": 10,
}


@dataclass
class Document:
    layout: str
    tokens: tuple[str, ...]
    tags: tuple[str, ...]


def read(path):
    tokens, tags = [], []
    invalid = 0
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        if next(reader)[1].strip().upper() != "TAG":
            raise ValueError("Unexpected MIDD header")
        for row in reader:
            if not row:
                continue
            label = row[1].strip().upper() if len(row) > 1 else ""
            invalid += int(not re.fullmatch(r"O|[BI]-[A-Z_]+", label))
            tokens.append(" ".join(row[0].strip().split()))
            tags.append(label if label in TAGS else "O")
    if not tokens:
        raise ValueError("Empty MIDD stream")
    return Document(path.parent.name, tuple(tokens), tuple(tags)), invalid


def corpus(root):
    groups = defaultdict(list)
    invalid = 0
    for path in sorted(root.glob("Layout[1-4]/*.csv")):
        doc, bad = read(path)
        invalid += bad
        groups[tuple(t.casefold() for t in doc.tokens)].append(doc)
    kept = []
    conflicts = duplicates = 0
    for group in groups.values():
        if len({(doc.layout, doc.tags) for doc in group}) > 1:
            conflicts += len(group)
        else:
            kept.append(group[0])
            duplicates += len(group) - 1
    return kept, {
        "files": sum(map(len, groups.values())),
        "invalid_tags": invalid,
        "conflicting_files": conflicts,
        "duplicates": duplicates,
        "documents": len(kept),
    }


def spans(tags):
    """An I tag continues only an immediately preceding entity of the same kind."""
    active, start = None, 0
    result = set()
    for i, tag in enumerate([*tags, "O"]):
        field = tag[2:] if tag != "O" else None
        if active and (field != active or tag.startswith("B-")):
            result.add((active, start, i))
            active = None
        if field and not active:
            active, start = field, i
    return result


def features(tokens):
    shapes = []
    cues = []
    for word in tokens:
        digits = sum(c.isdigit() for c in word)
        letters = sum(c.isalpha() for c in word)
        shapes.append(
            [
                len(word),
                digits,
                letters,
                word.isupper(),
                "/" in word,
                "-" in word,
                "." in word,
                "," in word,
                ":" in word,
            ]
        )
        cues.append(KEYWORDS.get(re.sub("[^a-z]", "", word.lower()), 0))
    shape = np.array(shapes, dtype=np.float32)
    base = np.column_stack([shape, np.asarray(cues, dtype=np.float32)])
    padded = np.pad(base, ((4, 2), (0, 0)))
    context = np.column_stack([padded[i : i + len(tokens)] for i in range(7)])
    position = np.arange(len(tokens), dtype=np.float32) / len(tokens)
    return shape, np.column_stack([context, position])


def compare(expected, prediction):
    truth = spans(expected)
    found = spans(prediction)
    counts = {}
    for field in FIELDS:
        want = {span for span in truth if span[0] == field}
        got = {span for span in found if span[0] == field}
        counts[field] = [len(want & got), len(got - want), len(want - got)]
    return counts


def fold(docs, matrix, target, layout):
    train = np.repeat([doc.layout != layout for doc in docs], [len(d.tokens) for d in docs])
    model = ExtraTreesClassifier(
        n_estimators=24, max_depth=16, min_samples_leaf=2, random_state=42, n_jobs=1
    )
    model.fit(matrix[train], target[train])
    labels = model.predict(matrix[~train])
    totals = {key: [0, 0, 0] for key in FIELDS}
    offset = 0
    for doc in docs:
        if doc.layout != layout:
            continue
        end = offset + len(doc.tokens)
        counts = compare(doc.tags, [TAGS[i] for i in labels[offset:end]])
        for field, values in counts.items():
            for i, value in enumerate(values):
                totals[field][i] += value
        offset = end
    if offset != len(labels):
        raise ValueError("Predictions are misaligned")
    return totals


def evaluate():
    docs, audit = corpus(ROOT)
    layouts = sorted({d.layout for d in docs})
    if len(layouts) != 4 or audit["files"] != 708:
        raise ValueError("Expected all four layouts of MIDD v1")
    print("Corpus audit", audit, flush=True)
    target = np.array([TAGS.index(tag) for doc in docs for tag in doc.tags])
    blocks = [features(doc.tokens) for doc in docs]
    rows = []
    for index, name in enumerate(("shape", "context")):
        matrix = np.vstack([block[index] for block in blocks])
        for layout in layouts:
            counts = fold(docs, matrix, target, layout)
            n = sum(doc.layout == layout for doc in docs)
            rows.append(dict(model=name, layout=layout, documents=n, counts=counts))
            print(name, layout, n, "scored", flush=True)
    return {"audit": audit, "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evaluate", action="store_true", required=True)
    parser.parse_args()
    result = evaluate()
    Path("data/midd/counts.json").write_text(json.dumps(result, indent=2) + "\n")
