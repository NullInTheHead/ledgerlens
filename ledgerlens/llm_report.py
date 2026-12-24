"""Recreate the local model report from saved answers. No inference or private data."""

import argparse
import json
import math
import statistics
from collections import Counter
from pathlib import Path

from .llm_challenge import GEMMA, KINDS, LABELS, challenge, fingerprint, measure

PUBLISHED = Path("reports/llm")
POLICIES = {"rules": "Exact labels", "gemma": "Gemma 3 1B", "fallback": "Rules then Gemma"}


def proportion(successes: int, n: int) -> str:
    """Display a count and a 95% Wilson score interval, including at either endpoint."""
    if n == 0:
        return "—"
    z = 1.959963984540054
    p = successes / n
    denominator = 1 + z**2 / n
    center = (p + z**2 / (2 * n)) / denominator
    half = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denominator
    return f"{successes}/{n} [{max(0, center - half):.0%}, {min(1, center + half):.0%}]"


def score(saved: dict, model=GEMMA, *, extension=False):
    items = challenge(extension)
    if saved["fingerprint"] != fingerprint(items, model):
        raise ValueError("Challenge prompt, data or configuration changed")
    if [row["id"] for row in saved["rows"]] != [item.key for item in items]:
        raise ValueError(f"Expected all {len(items)} ordered cases exactly once")
    results = []
    for item, row in zip(items, saved["rows"], strict=True):
        if row["error"] and row["raw"]:
            raise ValueError("A failed call cannot supply a prediction")
        if not math.isfinite(row["seconds"]) or row["seconds"] < 0:
            raise ValueError("Invalid elapsed time")
        if (row["output_tokens"] or 0) > 80:
            raise ValueError("Output exceeded the decoding budget")
        results.append((item, measure(item, row["raw"], model)))
    return results


def markdown(saved: dict) -> str:
    results = score(saved)
    lines = [
        "# Can a local model recover renamed invoice fields?",
        "",
        "Twenty new synthetic text excerpts, six source positions each. "
        "Rows below use the same excerpts. Brackets give 95% Wilson intervals "
        "for document counts, conditional on the experiment design. "
        "With only four examples per condition these results are descriptive.",
        "",
        "| Route | Correct fields | All six correct | Proposed | Unsafe among proposals |",
        "|---|---:|---:|---:|---:|",
    ]
    for key, name in POLICIES.items():
        route = [out[key] for _, out in results]
        fields = len(route) * len(LABELS)
        correct = fields - sum(len(row["errors"]) for row in route)
        exact = sum(not row["errors"] for row in route)
        proposed = sum(not row["review"] for row in route)
        unsafe = sum(row["unsafe"] for row in route)
        lines.append(
            f"| {name} | {correct}/{fields} | {proportion(exact, len(route))} | "
            f"{proportion(proposed, len(route))} | {proportion(unsafe, proposed)} |"
        )

    lines.extend(
        [
            "",
            "An exact extraction can still need review. For example, an invoice may print "
            "a total that contradicts its subtotal and tax. Conversely a pointer to a buyer "
            "identifier can pass format validation while referring to the wrong party.",
            "",
            "## Documents with six correct positions",
            "",
            "| Condition | Exact labels | Gemma 3 1B | Rules then Gemma |",
            "|---|---:|---:|---:|",
        ]
    )
    for kind in KINDS:
        subset = [out for item, out in results if item.kind == kind]
        counts = [sum(not row[key]["errors"] for row in subset) for key in POLICIES]
        lines.append(f"| {kind} | " + " | ".join(f"{n}/{len(subset)}" for n in counts) + " |")
    misses = Counter(k for _, out in results for k in out["gemma"]["errors"])
    invalid = sum("invalid_output" in out["gemma"]["review"] for _, out in results)
    reused = sum("reused_line" in out["gemma"]["review"] for _, out in results)
    calls = sum(bool(out["rules"]["review"]) for _, out in results)
    errors = sum(bool(row["error"]) for row in saved["rows"])
    times = [row["seconds"] for row in saved["rows"]]
    lines.extend(
        [
            "",
            "## What failed",
            "",
            "Wrong model pointers by field, including omissions and invalid responses.",
            "",
            "| Field | Missing or incorrect |",
            "|---|---:|",
            *(f"| {k} | {misses[k]}/20 |" for k in LABELS),
            "",
            f"The runtime reported {errors} failed calls. Of 20 responses, {invalid} failed "
            f"the output contract and {reused} reused a source line across fields. "
            "Both conditions trigger review.",
            "",
            "## Cost and scope",
            "",
            f"One CPU thread, 512-token context, 80-token output cap. The median request "
            f"took {statistics.median(times):.2f} s. Total request time was {sum(times):.2f} s. "
            "These timings exclude model loading and waits for the shared resource lock.",
            "",
            f"Fallback would request the model on {calls}/20 excerpts. The comparison ran "
            "all 20 locally to score the model-only baseline. No paid API was used.",
            "",
            "See [the protocol](../../docs/llm-protocol.md) and "
            "[raw answers](predictions.json). This is a line-selection experiment. "
            "The published PDF, OCR and settlement benchmark is separate.",
        ]
    )
    return "\n".join(lines) + "\n"


def verify(folder: Path) -> None:
    saved = json.loads((folder / "predictions.json").read_text())
    if markdown(saved) != (folder / "report.md").read_text():
        raise ValueError("Published language model report does not match raw answers")
    print("Local model challenge · 20 excerpts · 3 policies checked")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--predictions", type=Path)
    args = parser.parse_args()
    if args.check:
        verify(PUBLISHED)
    elif args.predictions:
        saved = json.loads(args.predictions.read_text())
        print(markdown(saved), end="")
    else:
        parser.error("choose --check or --predictions FILE")
