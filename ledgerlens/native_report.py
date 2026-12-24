"""Rebuild the development-only comparison without model weights or frozen test data."""

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from .extract import extract, ingest
from .microinfer import FIELDS, PROMPT, grounded, headers
from .models import Label
from .native_stream import Failure
from .synthetic import build, digest

ROOT = Path("reports/microinfer")


def rules_pair(doc):
    subset = doc.model_copy(update={"spans": headers(doc)})
    raw = extract(subset, "rules").invoice.model_dump(mode="json")
    try:
        return grounded(doc, json.dumps({k: raw[k] for k in FIELDS})).invoice
    except Failure:
        return None


def comparison(run, folder):
    manifest = json.loads(Path("docs/dev.json").read_text())
    keys = [name for name in manifest if name.endswith(".pdf")][3:23]
    if [row["fixture"] + ".pdf" for row in run["rows"]] != keys or run["prompt_sha"] != digest(
        PROMPT.encode()
    ):
        raise ValueError("Mismatch in development inputs")
    generated = build("dev", folder, n=26)
    counts = Counter()
    elapsed = []
    for row, filename in zip(run["rows"], keys, strict=True):
        if generated[filename] != manifest[filename]:
            raise ValueError("Unexpected development fixture")
        path = folder / "dev" / filename
        doc = ingest(path.read_bytes())
        truth = Label.model_validate_json(path.with_suffix(".json").read_bytes()).invoice
        rules = rules_pair(doc)
        counts["rules"] += int(
            rules is not None and all(getattr(rules, k) == getattr(truth, k) for k in FIELDS)
        )
        counts["native"] += all(row["correct"][k] for k in FIELDS)
        for k in FIELDS:
            counts[k] += row["correct"][k]
        counts["review"] += row["decision"] == "REVIEW"
        counts["multi"] += doc.pages > 1
        counts["multi_blocked"] += doc.pages > 1 and row["status"] != "grounded"
        counts[row["status"]] += 1
        for a in row["attempts"]:
            elapsed.append(a["duration_ms"])
            counts["fence"] += a["envelope"] == "json_fence"
    failures = (
        ", ".join(
            f"{n} {key}"
            for key, n in sorted(
                Counter(r["status"] for r in run["rows"] if r["status"] != "grounded").items()
            )
        )
        or "none"
    )
    note = (
        "No pair failed the evidence check."
        if failures == "none"
        else f"The failed pairs had these statuses, {failures}."
    )
    takeaway = (
        "The native reader gave no additional correct pairs on this sample."
        if counts["native"] == counts["rules"]
        else "The two readers differed in the number of correct pairs."
    )
    return f"""# MicroInfer on 20 additional development invoices

**{counts["native"]}/20** native Qwen readings recovered both fields with unique source evidence.
Exact-label rules passed the same check on **{counts["rules"]}/20**.
The policy required review for **{counts["review"]}/20** native readings because
the experiment omits supplier and financial fields.

Both readers saw the same first three colon-bearing lines of each synthetic PDF.
We checked each pair against all labelled source spans before comparing it to
the generated label. The pair is withheld if either value fails.

| Check | Count |
|---|---:|
| Pairs with unique source evidence | {counts["grounded"]}/20 |
| Correct invoice numbers after withholding | {counts["number"]}/20 |
| Correct issue dates after withholding | {counts["issued"]}/20 |
| Multi-page PDFs | {counts["multi"]}/20 |
| Withheld on multi-page PDFs | {counts["multi_blocked"]} |
| Attempts with a JSON fence | {counts["fence"]}/{len(elapsed)} |

{note} The earlier [two-page case](headers.json) shows one limit.
A repeated label can fail the unique-source requirement even if both
appearances contain the same text.

The {len(elapsed)} native attempts took {sum(elapsed) / 1000:.3f} seconds in aggregate.
Median attempt time was {median(elapsed) / 1000:.3f} seconds, including startup,
response parsing and evidence checks. Each process loaded the INT8 model afresh.
This measures one laptop under its current load. It does not isolate decoder speed.

{takeaway} The exact-label reader works without loading a language model.

These are the next 20 development text PDFs after the three used to refine the
integration. They share synthetic layouts and exclude scans. The results cannot
establish performance on unfamiliar invoices or full-document settlement.

Run `python -m ledgerlens.native_report --check` to regenerate the comparison
from the development manifest and saved readings.

[Protocol and early failures](../../docs/microinfer.md) · [Saved attempts](additional.json)
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    path = ROOT / "report.md"
    with TemporaryDirectory() as directory:
        text = comparison(json.loads((ROOT / "additional.json").read_text()), Path(directory))
    if args.check:
        if path.read_text() != text:
            raise SystemExit("Native integration report mismatch")
        print("Verified 20 local development cases against the saved readings.")
    else:
        path.write_text(text)


if __name__ == "__main__":
    main()
