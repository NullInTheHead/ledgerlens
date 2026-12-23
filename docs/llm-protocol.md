# Local language model experiment

This experiment asks if a 1B parameter model can point at the right evidence when six invoice labels vary. It runs separately from the frozen settlement benchmark. Neither the web application nor CI passes a document into a model.

## Frozen protocol

* Generate 20 new synthetic invoice excerpts from seed 2026122401. There are four per condition, with randomized line order. The five conditions are standard labels, alternate labels, plausible decoy fields, a missing required field, and a contradictory total. The generator embeds labels in code and sends only the numbered text lines. No private uploads, original development examples or held-out invoices enter the prompt.
* Compare an exact-label parser, Gemma 3 1B Q4_K_M and a fallback policy. Fallback keeps an exact-label proposal if it passes validation. Otherwise it tries the model output. All baselines use the same text and same checks. The controlled experiment runs the model once per excerpt so we can score every policy.
* Require exactly six schema-constrained integer pointers, one per field. Zero means absent. Reject out-of-range, duplicated, malformed or unsupported pointers, check identifier syntax and GSTIN checksum, parse the date, and require positive paise-precision amounts with subtotal plus tax equal to total. No generated value enters the ledger. A syntactically valid buyer ID can still impersonate the supplier, so the reference labels are essential.
* A field is correct only at the exact gold position, including zero for an absent field. Document exactness requires all six. A proposal is unsafe if any field is wrong, a required field is missing, or the printed total contradicts the components. Keep infrastructure failures in the denominator as full misses for model extraction, and send invalid model output to review.
* Report counts and uncertainty for this small, deliberately balanced stress set. These excerpts isolate header extraction. They do not test OCR, table parsing or bank reconciliation. Do not infer relative model quality on real documents. Freeze the examples, prompt, grammar and acceptance rule before the first run. No model or prompt selection on this set.

## Reproduction

Use Python 3.13 with the project dependencies. The Mac defaults target the llama.cpp server executable included in Ollama and an existing unmodified Gemma 3 1B model blob. This command does not download a model or contact any remote service.

```sh
python -m ledgerlens.llm_challenge --run-local
```

On another POSIX installation pass `--server /path/to/llama-server --gguf /path/to/the/pinned.gguf`. The runner verifies the weight digest, temporarily serves only on loopback with a random API key, disables GPU offload, sets one thread, limits context to 512 tokens and caps generation at 80 tokens. The connection timeout is 90 seconds and the startup deadline is 150 seconds. The runner closes the server between groups of four. Pass `--lock /existing/directory/job.lock` for cooperative scheduling with other local jobs.

Completed requests, including failures, are cached under `data/llm/<fingerprint>/`. The fingerprint covers generated examples, prompt, schema, decoding settings and weights. Rerun the same command after an interruption to resume missing rows. Start in a fresh checkout for an independent replication. No hosted model or paid service is involved.

## Scoring

Run `python -m ledgerlens.llm_report --predictions PATH` on the completed predictions file reported by the runner. It checks the fingerprint and example order before comparing references to the generated gold positions. The scorer reports field counts, exact-document counts, proposed acceptances, unsafe proposals and two-sided Wilson intervals for document proportions. The intervals assume independent documents and cannot capture uncertainty about layout selection. Each condition has only four observations. Request timing excludes startup, lock contention and model loading.

The model is intentionally restricted to a tiny, already available checkpoint. This measures one quantization, one prompt and one synthetic layout family. It is neither an OCR comparison nor a selection trial between generative models. The fallback reuses the same recorded model answers. Its call count is counterfactual. No human workload or savings were measured.

## Recorded run

[The published answers](../reports/llm/predictions.json) were generated on Apple M3 using the llama.cpp binary packaged with Ollama 0.33.3 and the existing Gemma 3 1B Q4_K_M weights. The runner verifies the exact blob using the SHA-256 digest in [llm_runtime.py](../ledgerlens/llm_runtime.py). Commit `12c1c65` fixed the examples, model, decoding, prompt and policy before inference. The 20-example experiment used a single model, a single prompt and one generation per document. Other tasks shared the laptop during inference, so the request timings should not be treated as isolated hardware benchmarks.

Run `python -m ledgerlens.llm_report --check` to regenerate and compare the Markdown report in memory. This command uses the recorded model output without starting the server.

## Interpretation

Gemma selected 23 of the 120 expected positions. The model reused one line for multiple fields in 19 responses. On S14 the schema allowed integers up to nine because some excerpts have nine lines, but the model selected line nine from an excerpt with only five lines. The output parser rejected this answer. The model generated valid JSON throughout. That did not ensure accurate evidence.

The exact parser retained all six correct positions in 16 of the 20 excerpts. Four of those documents omitted a field and four had a faulty total. The validator correctly requested review even though the extraction matched the printed text. Fallback replaced those correct extractions with uncertain model output and proposed no additional documents. The review desk therefore continues to use the earlier, separately evaluated header classifier. This experiment provides no evidence about larger models or alternative prompts.
