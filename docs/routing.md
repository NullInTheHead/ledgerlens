# How to reproduce the full invoice comparison

[Protocol and spending limit](../reports/routing/protocol.md) · [Synthetic fixture](../reports/routing/cohort.json) · [Policy implementation](../ledgerlens/route_eval.py) · [Decision tests](../tests/test_routing.py)

This study extends the original settlement comparison with real model calls on a different synthetic cohort. It keeps the original test log intact. The 100-excerpt study only checked header positions. Here the paths also include the shared item parser, source evidence, the validator, the simulated bank and the review decision. Local means Qwen in this study. It meant a character classifier in the original experiment.

## Offline checks

Use the Python environment from the README. Run the two focused test files with no model or network access.

```sh
python -m pytest tests/test_route_models.py tests/test_routing.py
```

The tests use controlled development readings to check the complete pipeline, including a rejected response, late fallback, malformed output, changed input, a repeated test attempt and a stale report. They never use the held-out scoring labels. The existence of the protocol and tests alone says nothing about model quality.

After publication of the reading archives and freeze, run the following command. It checks the development sweep and, when the final manifest is present, regenerates and compares all test results and the SVG in memory.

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
