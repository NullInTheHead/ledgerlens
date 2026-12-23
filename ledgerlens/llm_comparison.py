"""Replay saved generations side by side. This module performs no inference."""

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import median

from .llm_challenge import GEMMA, KINDS, LABELS, QWEN
from .llm_report import PUBLISHED, proportion, score

FOLLOWUP = Path("reports/qwen")


def counts(route):
    n = len(route)
    correct = len(LABELS) * n - sum(len(row["errors"]) for row in route)
    exact = sum(not row["errors"] for row in route)
    proposed = sum(not row["review"] for row in route)
    unsafe = sum(row["unsafe"] for row in route)
    return (
        f"{correct}/{len(LABELS) * n} | {proportion(exact, n)} | "
        f"{proportion(proposed, n)} | {proportion(unsafe, proposed)}"
    )


def comparison(gemma: dict, qwen: dict) -> str:
    first = score(gemma, GEMMA)
    second = score(qwen, QWEN)
    routes = {
        "Exact labels": [out["rules"] for _, out in first],
        "Gemma 3 1B": [out["gemma"] for _, out in first],
        "Qwen2.5 1.5B": [out["qwen"] for _, out in second],
        "Rules then Gemma": [out["fallback"] for _, out in first],
        "Rules then Qwen": [out["fallback"] for _, out in second],
    }
    for (a, left), (b, right) in zip(first, second, strict=True):
        if a != b or left["rules"] != right["rules"]:
            raise ValueError("Both models must use the same examples and rules")
    lines = [
        "# Two small instruction models on identical invoice excerpts",
        "",
        "This follow-up reused 20 synthetic cases after the first result was known. "
        "The comparison is exploratory. The original Gemma run and all rules are fixed. "
        "Each model used its native chat wrapper around the same user request.",
        "",
        "## Extraction and review",
        "",
        "| Route | Correct fields | All six correct | Proposed | Unsafe among proposals |",
        "|---|---:|---:|---:|---:|",
        *(f"| {name} | {counts(rows)} |" for name, rows in routes.items()),
        "",
        "Brackets give 95% Wilson intervals for document counts. A dash means the rate "
        "is undefined. A printed error can be extracted correctly and still need review. "
        "A fallback route keeps rules-based proposals and uses the recorded model output "
        "only for cases that failed the rules.",
        "",
        "## Correct fields by condition",
        "",
        "| Condition | Exact labels | Gemma | Qwen | Gemma fallback | Qwen fallback |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for kind in KINDS:
        positions = [i for i, (item, _) in enumerate(first) if item.kind == kind]
        totals = [
            sum(len(LABELS) - len(rows[i]["errors"]) for i in positions) for rows in routes.values()
        ]
        lines.append(
            f"| {kind} | "
            + " | ".join(f"{x}/{len(positions) * len(LABELS)}" for x in totals)
            + " |"
        )
    lines.extend(
        [
            "",
            "## Evidence checks and latency",
            "",
            "| Model | Failed calls | Invalid responses | Reused lines | Median request |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for name, saved in [("Gemma 3 1B", gemma), ("Qwen2.5 1.5B", qwen)]:
        reasons = Counter(reason for prediction in routes[name] for reason in prediction["review"])
        failures = sum(bool(row["error"]) for row in saved["rows"])
        timing = median(row["seconds"] for row in saved["rows"])
        lines.append(
            f"| {name} | {failures} | {reasons['invalid_output']} | "
            f"{reasons['reused_line']} | {timing:.2f} s |"
        )
    lines.extend(
        [
            "",
            "The invalid count includes failed calls and pointers outside the source. "
            "The reused-line count only includes responses that pass that initial parsing "
            "step. Other responses can fail a date, identifier or arithmetic check.",
            "",
            "Request time excludes loading "
            "and resource waits. Both runs shared a laptop with other jobs. The same single CPU "
            "thread limit applied to both models. No private invoices or cloud API were used.",
            "",
            "[Protocol and weights](../../docs/qwen.md) · [Original run](../llm/report.md) · "
            "[Gemma answers](../llm/predictions.json) · [Qwen answers](predictions.json)",
        ]
    )
    return "\n".join(lines) + "\n"


def replay(qwen_file: Path):
    return comparison(
        json.loads((PUBLISHED / "predictions.json").read_text()),
        json.loads(qwen_file.read_text()),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true")
    group.add_argument("--predictions", type=Path)
    args = parser.parse_args()
    if args.check:
        if replay(FOLLOWUP / "predictions.json") != (FOLLOWUP / "report.md").read_text():
            raise ValueError("Published comparison differs from recorded answers")
        print("20 paired excerpts · 5 routes checked")
    else:
        print(replay(args.predictions), end="")
