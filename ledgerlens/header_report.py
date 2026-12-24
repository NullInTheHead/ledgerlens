"""Compare the original 20 and the follow-up 80 with exactly one outcome per model and case."""

import argparse
import json
from pathlib import Path
from statistics import median

from .gemini_report import RESULTS, first_pass
from .llm_challenge import GEMMA, KINDS, LABELS, QWEN, challenge
from .llm_comparison import FOLLOWUP, counts
from .llm_report import PUBLISHED, score

ROOT = Path("reports/headers")
LOCAL = {"gemma": (GEMMA, PUBLISHED), "qwen": (QWEN, FOLLOWUP)}
NAMES = {"gemma": "Gemma 3 1B", "qwen": "Qwen2.5 1.5B", "gemini": "Gemini 3.5 Flash-Lite"}


def load(path):
    return json.loads(path.read_text())


def paired(data):
    """Only include models with a full, replayable second batch."""
    if not data or set(data) - NAMES.keys():
        raise ValueError("Expected at least one known model")
    items = challenge() + challenge(extension=True)
    routes = {}
    for key, batch in data.items():
        if key == "gemini":
            original = first_pass(load(RESULTS / "first-pass.json"))
            followup = first_pass(batch, extension=True)
        else:
            model, directory = LOCAL[key]
            original = score(load(directory / "predictions.json"), model)
            followup = score(batch, model, extension=True)
        combined = original + followup
        if [item for item, _ in combined] != items:
            raise ValueError("Mismatched prompts")
        rules = [result["rules"] for _, result in combined]
        if routes.setdefault("Exact labels", rules) != rules:
            raise ValueError("Mismatched baseline")
        routes[NAMES[key]] = [result[key] for _, result in combined]
    if "gemini" in data:
        hosted = routes[NAMES["gemini"]]
        for name, base in list(routes.items()):
            if base is hosted:
                continue
            routes[f"{name} then Gemini"] = [
                b if a["review"] else a for a, b in zip(base, hosted, strict=True)
            ]
    return routes


def table(routes, start):
    lines = [
        "| Route | Correct fields | All six correct | Proposed | Unsafe among proposals |",
        "|---|---:|---:|---:|---:|",
    ]
    lines.extend(f"| {name} | {counts(rows[start:])} |" for name, rows in routes.items())
    return lines


def report(data):
    routes = paired(data)
    items = challenge() + challenge(extension=True)
    lines = [
        "# Invoice headers · 100 synthetic excerpts",
        "",
        "Each excerpt asks for six source line numbers. A zero means a field is absent. "
        "A proposal requires six distinct, valid pointers and consistent arithmetic. "
        "A proposal is unsafe if a pointer is wrong, a field is missing or the sum conflicts. "
        "Brackets give 95% Wilson intervals for document counts.",
        "",
        "## Follow-up only · S21–S100",
        "",
        *table(routes, 20),
        "",
        "## Combined · S01–S100",
        "",
        "The first 20 cases were already known. The follow-up uses new synthetic values and "
        "permutations of the same five patterns. These results describe this generator only.",
        "",
        *table(routes, 0),
        "",
        "## Correct fields by condition across both batches",
        "",
        "| Route | Plain | Renamed | Decoys | Missing | Incorrect total |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, rows in routes.items():
        cells = []
        for kind in KINDS:
            subset = [r for r, i in zip(rows, items, strict=True) if i.kind == kind]
            n = len(subset) * len(LABELS)
            cells.append(f"{n - sum(len(r['errors']) for r in subset)}/{n}")
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    if "gemini" in data:
        lines.extend(
            [
                "",
                "## How often would the hosted model be needed?",
                "",
                "Each fallback reuses the saved Gemini answer only when the first extractor's "
                "validation fails. Counts below simulate routing on the same 100 cases. "
                "The comparison itself requested every case.",
                "",
                "| First extractor | Hosted calls | Additional proposals |",
                "|---|---:|---:|",
            ]
        )
        for name, rows in routes.items():
            fallback = routes.get(f"{name} then Gemini")
            if fallback is not None:
                calls = sum(bool(r["review"]) for r in rows)
                extra = calls - sum(bool(r["review"]) for r in fallback)
                lines.append(f"| {name} | {calls}/100 | {extra} |")
        failures = load(RESULTS / "first-pass.json")["rejections"] + data["gemini"]["rejections"]
        rejected = ", ".join(f"{row['id']} (HTTP {row['status']})" for row in failures)
        lines.extend(
            [
                "",
                f"Service rejections across both batches include {rejected}. "
                "An unanswered request counts as six missed positions and goes to review.",
            ]
        )
    lines.extend(
        [
            "",
            "## Follow-up inference",
            "",
            "| Model | Responses | Median request time | Input tokens | Output tokens |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for key, batch in data.items():
        rows = [r for r in batch["rows"] if not r["error"] and r["raw"]]
        elapsed = f"{median(r['seconds'] for r in rows):.2f} s" if rows else "—"
        prompts = sum(r["prompt_tokens"] or 0 for r in rows)
        tokens = sum(r["output_tokens"] or 0 for r in rows)
        lines.append(
            f"| [{NAMES[key]}]({key}.json) | {len(rows)}/80 | "
            f"{elapsed} | {prompts:,} | {tokens:,} |"
        )
    lines.extend(
        [
            "",
            "Token totals and request times cover completed responses only. Models use different "
            "tokenizers. Local timings exclude startup on a shared laptop. Hosted timing includes "
            "network time. The input is generated text. These results do not measure OCR, bank "
            "matching, real invoice accuracy or review time. The [settlement experiment]"
            "(../test/20261223T141426Z/report.md) stays separate.",
            "",
            "[Protocol](../../docs/gemini.md) · [Original 20 cases](../gemini/report.md)",
        ]
    )
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true")
    group.add_argument("--write", action="store_true")
    args = parser.parse_args()
    data = {k: load(ROOT / f"{k}.json") for k in NAMES if (ROOT / f"{k}.json").exists()}
    text = report(data)
    target = ROOT / "report.md"
    if args.check:
        if text != target.read_text():
            raise ValueError("Header report differs from saved evidence")
        print(f"100 paired cases checked for {', '.join(data)}")
    else:
        target.write_text(text)


if __name__ == "__main__":
    main()
