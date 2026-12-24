# How to reproduce the full invoice comparison

[Protocol and spending limit](../reports/routing/protocol.md) · [Synthetic fixture](../reports/routing/cohort.json) · [Policy implementation](../ledgerlens/route_eval.py) · [Decision tests](../tests/test_routing.py)

This study extends the original settlement comparison with real model calls on a different synthetic cohort. It keeps the original test log intact. The 100-excerpt study only checked header positions. Here the paths also include the shared item parser, source evidence, the validator, the simulated bank and the review decision. Local means Qwen in this study. It meant a character classifier in the original experiment.

## Where the 79 reviews came from

The [published comparison](../reports/routing/report.md) used 124 actual hosted attempts at ₹0 across all splits. Three of 20 development text requests, 12 of 100 test text requests and two of four development image requests returned HTTP 503. All are retained. The local runs provided 120 original and 120 reversed readings. The policy table simulates which requests each route would make from this shared archive.

This descriptive follow-up only reads saved prediction rows. It neither changes thresholds nor invokes a model.

| Gemini stage | Remaining | Left in review at this step |
|---|---:|---|
| Full cohort | 100 | — |
| Text response returned | 88 | 12 service failures |
| All five critical fields agree with labels | 85 | 3 total discrepancies |
| High-confidence debit link | 32 | 33 ambiguous and 20 absent matches |
| Proposed for acceptance | 21 | 11 blocked by other checks |

These are retrospective counts. The running system cannot use gold labels to decide whether to proceed. The first two exclusions overlap with other review reasons. Counting the first exclusion per invoice avoids counting it twice.

```python
import json
from pathlib import Path

root = Path("reports/routing")
rows = json.loads((root / "test.json").read_text())["rows"]
answers = json.loads((root / "test-readings.json").read_text())
offline = {
    name
    for name, reading in answers.items()
    if reading["gemini"]["attempts"][-1].get("error") == "HTTP 503"
}
responded = [r for r in rows["R2"] if r["id"] not in offline]
correct = [r for r in responded if not set(r["fields"]) - {"settlement"}]
linked = [r for r in correct if r["high"]]
assert [len(group) for group in (responded, correct, linked)] == [88, 85, 32]
assert all(set(r["fields"]) - {"settlement"} == {"total"} for r in responded if r not in correct)
assert all(r["correct_link"] for r in linked)
assert sum("R_NO_MATCH" in r["reasons"] for r in correct) == 20
assert sum("R_AMBIGUOUS_MATCH" in r["reasons"] for r in correct) == 33
proposals = {r["id"] for r in linked if r["accepted"]}
assert len(proposals) == 21
for route in ("R2", "R4", "R5", "R6", "Rules first"):
    assert {r["id"] for r in rows[route] if r["accepted"]} == proposals
    assert sum(r["hosted"] for r in rows[route]) == 100
```

The rules missed the invoice number and total on all 100 test examples. Qwen missed aggregate tax on all 100. Reversing the order of the candidate lines left no error-free pair for the disagreement experiment. With no local-only proposals, a positive-coverage comparison of proposal error was impossible. These results apply to these small models, prompts and template families.

## Offline checks

Use the Python environment from the README. Run the two focused test files with no model or network access.

```sh
python -m pytest tests/test_route_models.py tests/test_routing.py
```

The tests use controlled development readings to check the complete pipeline, including a rejected response, late fallback, malformed output, changed input, a repeated test attempt and a stale report. They never use the held-out scoring labels. The existence of the protocol and tests alone says nothing about model quality.

Run this command with the committed archives. It checks the development sweep and, when the final manifest is present, regenerates and compares all test results and the SVG in memory.

```sh
python -m ledgerlens.routing --check
```

## Collect a new replication

Use an isolated checkout of the pre-score revision. All calls are opt-in. The review desk has no connection to these runners. The supported inputs are fixed by SHA-256. Regenerating OCR with `python -m ledgerlens.route_data` writes a separate local replica. It does not overwrite the published snapshot.

1. Place the Qwen2.5 1.5B Instruct Q4_K_M GGUF under `data/models/` using the exact name and SHA-256 in [llm_challenge.py](../ledgerlens/llm_challenge.py). Supply a compatible llama.cpp server binary. Run `python -m ledgerlens.route_models --run-synthetic local --server /path/to/llama-server`. Inference uses one CPU thread and a 1,024-token context. The first and reverse passes read the same documents. A STOP file in `data/routing/local/` requests exit after the current batch.
2. Only for a verified free project with permission to send synthetic text and four sets of page images, supply GEMINI_API_KEY privately in the environment and run `python -m ledgerlens.route_models --run-synthetic hosted`. Billing status cannot be inferred from the key. The request ceiling limits calls, not provider pricing. Never put the key in the repository. A quota error ends the process. Resume against the same ignored cache.
3. Run `python -m ledgerlens.routing --freeze-dev`. Inspect and commit the development manifest, readings and metrics before opening the held-out evaluation. Changes to the cohort, prompt or scorer invalidate the run.
4. Run `python -m ledgerlens.routing --score-test-once` exactly once. It creates an exclusive run record before scoring. Do not delete the record or tune on test errors. Use `--check` for subsequent offline verification.

Real invoices, transaction histories, uploaded files, labels and model credentials are excluded from requests. A shared text parser limits what either model can recover. A field missing from its candidate lines cannot be selected even when an image is present. The page comparison measures help in choosing a line.
