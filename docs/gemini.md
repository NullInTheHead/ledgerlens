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
