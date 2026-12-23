"""Repeat the context model with familiar layouts and out-of-fold documents."""

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
from sklearn.model_selection import StratifiedKFold

from .midd import ROOT, TAGS, corpus, features, fold


def assign(docs):
    """Stratification uses layout only. A whole stream goes into one fold."""
    splitter = StratifiedKFold(4, shuffle=True, random_state=42)
    labels = [d.layout for d in docs]
    groups = [None] * len(docs)
    for i, (_, test) in enumerate(splitter.split(docs, labels)):
        for index in test:
            groups[index] = f"Fold{i + 1}"
    return [replace(d, layout=group) for d, group in zip(docs, groups, strict=True)]


def evaluate():
    docs, audit = corpus(ROOT)
    if len(docs) != 682 or audit["files"] != 708:
        raise ValueError("Expected the original deduplicated evaluation corpus")
    grouped = assign(docs)
    target = np.array([TAGS.index(tag) for doc in docs for tag in doc.tags])
    matrix = np.vstack([features(doc.tokens)[1] for doc in docs])
    rows = []
    for group in sorted({d.layout for d in grouped}):
        counts = fold(grouped, matrix, target, group)
        n = sum(doc.layout == group for doc in grouped)
        rows.append(dict(model="context", layout=group, documents=n, counts=counts))
        print(group, n, "scored", flush=True)
    return {"audit": audit, "rows": rows}


if __name__ == "__main__":
    Path("data/midd/control.json").write_text(json.dumps(evaluate(), indent=2) + "\n")
