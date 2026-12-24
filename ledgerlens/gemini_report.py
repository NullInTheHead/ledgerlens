"""Score the hosted model's first attempt, retaining HTTP rejections as abstentions."""

import argparse
import json
from pathlib import Path
from statistics import median

from .gemini import MODEL_ID, Gemini
from .llm_challenge import GEMMA, KINDS, LABELS, QWEN, challenge, fingerprint, measure
from .llm_comparison import FOLLOWUP, counts
from .llm_report import PUBLISHED, score

RESULTS = Path("reports/gemini")


def first_pass(saved, *, extension=False):
    items = challenge(extension)
    if saved["fingerprint"] != fingerprint(items, Gemini):
        raise ValueError("Changed challenge configuration")
    rows = saved["rows"]
    rejected = saved["rejections"]
    ids = [r["id"] for r in rows + rejected]
    if sorted(ids) != sorted(i.key for i in items):
        raise ValueError("Require one outcome per case")
    minimum = 500 if extension else 400
    if any(not minimum <= r["status"] < 600 for r in rejected):
        raise ValueError("Expected HTTP rejection status")
    answers = {}
    for row in rows:
        if extension and (row["error"] or row["finish"] != "STOP"):
            if row["raw"]:
                raise ValueError("Incomplete call supplied a prediction")
            continue
        if row["version"] != MODEL_ID or row["finish"] != "STOP" or row["error"]:
            raise ValueError("Unexpected response metadata")
        if not 0 < row["output_tokens"] <= 80 or not 0 <= row["seconds"] < 120:
            raise ValueError("Unexpected response length or duration")
        answers[row["id"]] = row["raw"]
    return [(item, measure(item, answers.get(item.key, ""), Gemini)) for item in items]


def report(saved):
    hosted = first_pass(saved)
    local = score(json.loads((PUBLISHED / "predictions.json").read_text()), GEMMA)
    qwen = score(json.loads((FOLLOWUP / "predictions.json").read_text()), QWEN)
    routes = {
        "Exact labels": [out["rules"] for _, out in hosted],
        "Gemma 3 1B": [out["gemma"] for _, out in local],
        "Qwen2.5 1.5B": [out["qwen"] for _, out in qwen],
        "Gemini 3.5 Flash-Lite": [out["gemini"] for _, out in hosted],
        "Rules then Gemini": [out["fallback"] for _, out in hosted],
    }
    rows = saved["rows"]
    n = len(rows)
    errors = ", ".join(f"{r['id']} (HTTP {r['status']})" for r in saved["rejections"])
    correct = sum(len(LABELS) - len(r["gemini"]["errors"]) for _, r in hosted)
    lines = [
        "# Can a hosted model recover renamed invoice fields?",
        "",
        "These exploratory results reuse the 20 synthetic excerpts from the local experiments. "
        "Each field must point to the right input line, or to zero for a missing field. "
        "The validation rules remain unchanged.",
        "",
        f"Gemini returned {n}/20 answers. It identified {correct}/{n * len(LABELS)} fields "
        f"on answered requests. Service failures included {errors or 'none'}. "
        "Each unanswered request counts as six misses and requires review.",
        "",
        "| Route | Correct fields | All six correct | Proposed | Unsafe among proposals |",
        "|---|---:|---:|---:|---:|",
        *(f"| {name} | {counts(route)} |" for name, route in routes.items()),
        "",
        "Brackets show 95% Wilson intervals. The fallback keeps validated exact-label proposals "
        "and uses Gemini only for the other cases. A correct pointer can still refer to a "
        "contradictory total. The validator must check the amounts separately.",
        "",
        "## Correct field positions by condition",
        "",
        "| Condition | Exact labels | Gemma | Qwen | Gemini | Gemini fallback |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for kind in KINDS:
        indices = [i for i, (item, _) in enumerate(hosted) if item.kind == kind]
        values = [
            sum(len(LABELS) - len(route[i]["errors"]) for i in indices) for route in routes.values()
        ]
        lines.append(f"| {kind} | " + " | ".join(f"{v}/24" for v in values) + " |")
    lines.extend(
        [
            "",
            "## Limits",
            "",
            f"The median completed request took {median(r['seconds'] for r in rows):.2f} s "
            "including network time. Tokenizers, decoding engines and hardware differed. "
            "Each condition has four cases. The prompts used generated text only, with no OCR "
            "or bank matching. These results cannot predict savings or safety on real invoices. "
            "The hosted route stays out of the review desk.",
            "",
            "[Protocol](../../docs/gemini.md) · [Recorded first attempts](first-pass.json) · "
            "[Local results](../qwen/report.md)",
        ]
    )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = report(json.loads((RESULTS / "first-pass.json").read_text()))
    if args.check:
        if text != (RESULTS / "report.md").read_text():
            raise ValueError("Hosted comparison differs from recorded attempts")
        print("20 first attempts checked offline")
    else:
        print(text, end="")
