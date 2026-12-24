# Hosted comparison on the synthetic header challenge

The exact-label parser, Gemma and Qwen results are known. This is an exploratory follow-up.
Reuse the 20 generated text excerpts, task wording, six integer line pointers and
[acceptance checks](llm-protocol.md). Compare Gemini 3.5 Flash-Lite alone and as the fallback
for exact-label cases that need review. Score field positions, exact documents, proposals
and unsafe proposals. Keep the 100-document settlement experiment untouched.

The runner uses one response per case, seed 120, temperature zero, an 80-token generation
limit, minimal thinking and a JSON schema. Tokenization, serving and constrained decoding
differ across runtimes. The hosted model name can refer to updated weights. Save the returned
version and finish reason. Count incomplete answers and transport failures as misses.
HTTP rejections stop the run before a prediction is recorded. Resume only missing cases.
Keep the same prompt and model even if the first result is poor.

Run only with an explicitly selected free project. The [provider's terms](https://ai.google.dev/gemini-api/terms)
apply to the generated prompts. The CLI takes no invoice file, database or user text.
It reads a Gemini key from the environment for this optional run. Normal application and
test commands never call the API.

```sh
python -m ledgerlens.gemini --run-synthetic
```

Checkpoint files are under the ignored directory `data/gemini/`. Only the model's field
pointers, timing, token counts and response status are needed for offline analysis.

## First pass

Commit `204a61e` fixed this protocol before the first call. The service returned 19
complete responses and then rejected S20 with HTTP 503. The runner stopped before writing
a result for that request. The [first-pass record](../reports/gemini/first-pass.json)
preserves the status separately from the 19 model answers. The [report](../reports/gemini/report.md)
counts the failed attempt as six missed fields and no proposal. Its latency summary includes
only completed requests. Any later retry belongs in a separate analysis.

Run `python -m ledgerlens.gemini_report --check` to recompute the table offline. No API
key is needed for verification. The hosted route identified all 24 aliased positions on
these four examples. This is an observation on deliberately chosen cases. It does not
establish that sending a real invoice to a hosted model would be appropriate.

## Extending the comparison to 100 excerpts

The follow-up uses S21–S100, sixteen new cases per condition. Their issue dates
run backwards from September 30, 2026 to keep every date unique and earlier than
the fixed decoy due date. The four missing fields rotate equally often. The
prompt, six output fields, decoding budget and validation checks stay frozen.
The models see the same excerpts. We report the 80 new cases separately, then
pool them with S01–S20, retaining the S20 failure. These remain synthetic text
excerpts, separate from the frozen 100-invoice settlement study.

Generate the follow-up locally with the original weights and llama.cpp binary.

```sh
python -m ledgerlens.llm_challenge --run-local --model gemma --extension
python -m ledgerlens.llm_challenge --run-local --model qwen --extension
```

For the hosted follow-up, send at most one generation per new case. Count an
unavailable service (HTTP 5xx), transport failure, truncated output or malformed
answer as a miss. Save outcomes before continuing. Stop on quota, authorization or
request errors and leave unattempted cases pending. Never infer their results.
A combined hosted score requires all 100 outcomes. Report per-condition field
accuracy, exact documents, proposals and unsafe proposals alongside the rules
baseline. Use the original Wilson intervals for document-level counts.

```sh
python -m ledgerlens.gemini --run-synthetic --extension
```

The opt-in hosted command reads `GEMINI_API_KEY` from the environment.
It writes under a separate configuration fingerprint, leaves the first 20
records alone, and pauses on three consecutive HTTP 5xx responses. Repeating
the command resumes at the next missing case. Review the service status or
quota before doing so. The default 20-case command still stops at any HTTP
rejection.

### Offline replay

Use `python -m ledgerlens.header_report --check` to verify the
[published results](../reports/headers/report.md). Each completed batch lives in
`reports/headers/` under the model name (`gemini.json`, `gemma.json`,
`qwen.json`). To rebuild, copy the corresponding completed
`predictions.json` from its configuration-specific cache and run
`python -m ledgerlens.header_report --write`. The checker rejects partial
batches, duplicate IDs and changed fingerprints.

For each completed local model, also replay a sequential policy. Keep a
proposal if the six fields pass validation. Otherwise, use the cached
Gemini result for that same case if available. This secondary analysis
measures possible changes to the number of hosted requests without sending
any additional data. A fallback can change field accuracy in either direction.
