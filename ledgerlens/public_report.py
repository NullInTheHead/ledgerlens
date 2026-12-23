"""Reproduce the two public transfer tables from counts, without document contents."""

import argparse
import json
from pathlib import Path

from .cord import SHA256
from .midd import FIELDS

ROOT = Path("reports/public")


def metrics(counts):
    tp, fp, fn = map(sum, zip(*counts, strict=True))
    precision = f"{tp / (tp + fp):.1%}" if tp + fp else "—"
    recall = f"{tp / (tp + fn):.1%}" if tp + fn else "—"
    f1 = f"{2 * tp / (2 * tp + fp + fn):.1%}" if tp + fp + fn else "—"
    return f"{tp} | {fp} | {fn} | {precision} | {recall} | {f1}"


def validate_midd(data):
    audit = data["audit"]
    if (
        audit["files"] != 708
        or audit["documents"] + audit["duplicates"] + audit["conflicting_files"] != audit["files"]
    ):
        raise ValueError("Invalid MIDD audit")
    rows = data["rows"]
    expected = [(m, f"Layout{i}") for m in ("shape", "context") for i in range(1, 5)]
    if [(r["model"], r["layout"]) for r in rows] != expected:
        raise ValueError("Expected both models on four layouts")
    if sum(r["documents"] for r in rows[:4]) != audit["documents"]:
        raise ValueError("Incomplete MIDD folds")
    for row in rows:
        if set(row["counts"]) != set(FIELDS):
            raise ValueError("Expected all four target fields")
        for values in row["counts"].values():
            if len(values) != 3 or any(type(n) is not int or n < 0 for n in values):
                raise ValueError("Invalid span counts")
    for left, right in zip(rows[:4], rows[4:], strict=True):
        if left["documents"] != right["documents"]:
            raise ValueError("Unpaired folds")
        for key in FIELDS:
            if sum(left["counts"][key][::2]) != sum(right["counts"][key][::2]):
                raise ValueError("Annotated support changed between models")


def cord_summary(data):
    rows = data["rows"]
    if data["sha256"] != SHA256 or [r["index"] for r in rows] != list(range(100)):
        raise ValueError("Expected the complete CORD test split")
    for row in rows:
        if not 0 <= row["matched"] <= row["annotated"] or row["total_seen"] > row["has_total"]:
            raise ValueError("Inconsistent receipt counts")
        if row["error"] and (row["matched"] or row["total_seen"]):
            raise ValueError("Failed inputs cannot supply evidence")
    hits = sum(r["matched"] for r in rows)
    words = sum(r["annotated"] for r in rows)
    found = sum(r["total_seen"] for r in rows)
    totals = sum(r["has_total"] for r in rows)
    failures = sum(bool(r["error"]) for r in rows)
    return [
        "## OCR coverage on 100 Indonesian receipts",
        "",
        f"RapidOCR recovered {hits:,} of {words:,} annotated word occurrences "
        f"({hits / words:.1%}) under case and punctuation normalization. "
        f"{failures} inputs failed. Repeated tokens count only up to their reference frequency.",
        "",
        f"On {found}/{totals} receipts with a digit-bearing reference total "
        f"({found / totals:.1%}), at least one OCR span had exactly the same digits. "
        f"The remaining {100 - totals} receipts lack a usable textual total. "
        "A different field could contain the same number. This check ignores punctuation "
        "and cannot tell whether the application picked the correct amount.",
        "",
        "[CORD protocol](../../docs/cord.md) · [Per-receipt counts](cord.json) · "
        "[CORD v2 by Park et al.](https://huggingface.co/datasets/naver-clova-ix/cord-v2)",
    ]


def control_summary(midd, control):
    folds = control["rows"]
    if control["audit"] != midd["audit"] or [r["layout"] for r in folds] != [
        f"Fold{i}" for i in range(1, 5)
    ]:
        raise ValueError("Expected four control folds on identical streams")
    if sum(r["documents"] for r in folds) != midd["audit"]["documents"]:
        raise ValueError("Missing control documents")
    held = midd["rows"][4:]
    for row in folds:
        if row["model"] != "context" or set(row["counts"]) != set(FIELDS):
            raise ValueError("Control features changed")
        for values in row["counts"].values():
            if len(values) != 3 or any(type(n) is not int or n < 0 for n in values):
                raise ValueError("Invalid control counts")
    for key in FIELDS:
        support = [sum(sum(r["counts"][key][::2]) for r in group) for group in (held, folds)]
        if support[0] != support[1]:
            raise ValueError("Mismatched control labels")
    lines = [
        "## What changes when the layout is familiar?",
        "",
        "This exploratory control uses the same context classifier and documents. "
        "The first split holds out whole layouts. The second holds out documents "
        "while allowing other examples of every layout in training.",
        "",
        "| Test condition | TP | FP | FN | Precision | Recall | F1 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name, group in [("Unseen layout", held), ("Familiar layout", folds)]:
        pooled = [v for row in group for v in row["counts"].values()]
        lines.append(f"| {name} | {metrics(pooled)} |")
    lines.extend(
        [
            "",
            "The familiar-layout estimate would substantially overstate performance on new "
            "layouts. Training sizes and supplier mix also differ. The control was added after "
            "seeing the first four results. [Control counts](control.json)",
        ]
    )
    return lines


def size_check(cord, extra):
    rows = extra["rows"]
    failed = {r["index"]: r for r in cord["rows"] if r["error"]}
    if extra["sha256"] != SHA256 or [r["index"] for r in rows] != sorted(failed):
        raise ValueError("Size check must account for all rejected inputs exactly once")
    for row in rows:
        original = failed[row["index"]]
        if row["original_bytes"] <= 6_000_000 or any(
            row[key] != original[key] for key in ("annotated", "has_total")
        ):
            raise ValueError("Size or reference label mismatch")
        if not 0 <= row["matched"] <= row["annotated"] or row["total_seen"] > row["has_total"]:
            raise ValueError("Invalid additional matches")
        if row["error"] and (row["matched"] or row["total_seen"]):
            raise ValueError("Invalid error record")
    hits = sum(row["total_seen"] for row in rows)
    totals = sum(row["has_total"] for row in rows)
    recovered = sum(not row["error"] for row in rows)
    return (
        f"**Size diagnostic.** All {len(rows)} rejected PNGs exceeded 6 MB. After downsampling "
        f"and JPEG encoding, {recovered}/{len(rows)} reached OCR and {hits}/{totals} had a span "
        "matching the annotated total digits. This post-hoc test leaves the original counts "
        "and application limits unchanged. [Diagnostic counts](oversize.json)"
    )


def report(midd, cord, control, extra):
    validate_midd(midd)
    audit, rows = midd["audit"], midd["rows"]
    lines = [
        "# How does extraction transfer to public documents?",
        "",
        "The two tests isolate different stages. Neither uses bank transactions "
        "or sends document contents to a hosted model.",
        "",
        *control_summary(midd, control),
        "",
        "## Exact spans on unseen invoice layouts",
        "",
        f"Of {audit['files']} MIDD CSVs, {audit['duplicates']} repeated a token stream "
        f"and {audit['conflicting_files']} belonged to conflicting groups. "
        f"The experiment retained {audit['documents']} distinct streams. "
        f"Unrecognized annotations ({audit['invalid_tags']}) were treated as outside tags.",
        "",
        "Each row holds out the indicated layout and fits on the three others. "
        "A match requires the correct entity type and both token boundaries. "
        "Pooled F1 weights frequent entities and layouts more heavily.",
        "",
        "| Features | Test layout | Streams | TP | FP | FN | Precision | Recall | F1 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for model in ("shape", "context"):
        selected = [r for r in rows if r["model"] == model]
        for r in selected:
            lines.append(
                f"| {model} | {r['layout']} | {r['documents']} | {metrics(r['counts'].values())} |"
            )
        pooled = [values for r in selected for values in r["counts"].values()]
        lines.append(f"| {model} | Pooled | {audit['documents']} | {metrics(pooled)} |")
    lines.extend(
        [
            "",
            "### Context features by field",
            "",
            "| Field | TP | FP | FN | Precision | Recall | F1 |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for key in FIELDS:
        lines.append(f"| {key} | {metrics([r['counts'][key] for r in rows[4:]])} |")
    lines.extend(
        [
            "",
            "TP counts matched spans, FP counts extra predictions and FN counts missed entities. "
            "The models use labeled token streams for training. The scans are unavailable in "
            "this release. These models are separate from the review desk classifier.",
            "",
            "[MIDD protocol](../../docs/midd.md) · [Fold counts](midd.json) · "
            "[MIDD by Baviskar, Ahirrao and Kotecha](https://doi.org/10.5281/zenodo.5113009)",
            "",
            *cord_summary(cord),
            "",
            size_check(cord, extra),
            "",
            "Both sources use [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). "
            "The published files contain derived counts only.",
        ]
    )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = report(
        *(
            json.loads((ROOT / name).read_text())
            for name in ("midd.json", "cord.json", "control.json", "oversize.json")
        )
    )
    if args.check:
        if (ROOT / "report.md").read_text() != text:
            raise ValueError("Public benchmark report differs from counts")
        print("Twelve model folds and 100 receipts checked")
    else:
        print(text, end="")
