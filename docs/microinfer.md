# Optional MicroInfer shadow reader

This local integration runs a separate [MicroInfer](https://github.com/NullInTheHead/microinfer) checkout. It uses Qwen2.5-0.5B-Instruct INT8 in the C++ engine. The GPT-2 demo is unsuitable for this task. The local desk, Compose image and benchmark replays do not start the engine.

## First development run

On 24 December 2026, the first integration used the [native Qwen decoder](https://github.com/NullInTheHead/microinfer/commit/7343d9a9147813ba3c72577a366ed072d969c6e2) on three synthetic development PDFs (000, 001, 002). Each one received its own process and one CPU thread. The prompt included all lines containing a colon. The parse contract required a bare JSON object with an invoice number and ISO date. Both values needed unique matching evidence.

The [first run](../reports/microinfer/first.json) used four launches. The first two replies failed the schema check. The third request reached its 20-second deadline, then its one allowed retry also failed the schema check. **No pair passed.** The recorded statuses concern the entire answer. Raw replies are discarded, so the log cannot establish whether individual strings were correct. All three invoices went to review. The small run under concurrent workload is a development observation only.

## Header-only follow-up

The [follow-up run](../reports/microinfer/headers.json) reuses those three development PDFs. This time the prompt passed only the first three lines containing a colon. The parser accepted either bare JSON or a single complete Markdown JSON fence. The engine used two CPU threads and a 45-second timeout. Several variables changed at once, so this is a troubleshooting result. It does not isolate any one improvement.

| Development PDF | Prompt tokens | Generated tokens | Attempt time | Result |
|---|---:|---:|---:|---|
| 000 | 72 | 34 | 5.845 s | Both fields grounded and correct |
| 001 | 71 | 34 | 13.872 s | Both fields grounded and correct |
| 002 | 70 | 34 | 5.786 s | Evidence check failed |

All three replies had one JSON fence. Each launch loaded the model anew. Timings include process startup and response checks. The two-page invoice 002 repeats header labels, so the unique-source rule cannot accept it even if a copied value is correct. The adapter withholds both values if either is missing, has an invalid type, differs from the shown text or lacks a unique labelled source across the document. It rejects duplicate JSON keys and additional prose. **All three decisions remained REVIEW.** Returning two fields cannot establish that a complete invoice is safe to settle.

The [original reader](https://github.com/NullInTheHead/ledgerlens/tree/dc1c5a2) preserves the first settings. CI regenerates the three synthetic development PDFs, verifies their manifest entries and checks saved source indices, labels and policy outcomes without weights. This cannot reproduce wall-clock measurements or independently recover a discarded reply.

## Run locally

Use trusted sibling checkouts on macOS or Linux. Prepare the MicroInfer Python environment and dependencies as described in that project. Its fetch script downloads public weights and verifies their digests.

```sh
cd ../microinfer
tools/fetch_qwen.sh
python tools/qwen_export.py --bits 8
cmake -S . -B build -DBUILD_TEXT=ON -DCMAKE_BUILD_TYPE=Release
cmake --build build --target qwen_stream -j2
cd ../ledgerlens
. .venv/bin/activate
python -m ledgerlens.synthetic
python -m ledgerlens.microinfer --run --engine ../microinfer
```

The command opens the verified development manifest. No uploads, audit records, hosted API calls or frozen evaluation inputs enter the request. It launches a trusted local binary with an allowlisted environment. Treat the binary and model files as executable dependencies. Process bounds do not sandbox them.

The reader returns the same `Extraction` object as the rules and classifier readers. It feeds the existing validator, bank matcher and policy. Missing financial fields require review even when both header fields succeed. The output contains statuses, timing and correctness flags. It cannot approve a payment or modify the SQLite desk.

Each run allows four attempts across three cases, including at most one retry per case. Only a timeout or temporary process unavailability (exit 75) can retry, after a short delay. Broken streams, truncation, invalid JSON, unsupported values and ambiguous source spans stop immediately. The command locks out another native demo from the same checkout and kills an unfinished child on failure. The output limit is 40 tokens and 16 KiB of framed bytes. The default attempt deadline is 45 seconds. Use `--timeout` to choose a positive value up to 60 seconds. The 120-second shared deadline limits further inference, excluding Python startup and teardown. Exit 1 means incomplete extraction, as in the recorded run. Exit 2 means a setup failure.

Run `python -m pytest tests/test_microinfer.py tests/test_native_evidence.py` without weights. Tests exercise real pipes with a tiny fake child, partial UTF-8 pieces, oversized and malformed responses, timeouts, budget exhaustion, refusal and value grounding.

## Additional development cases

[The 20-document comparison](../reports/microinfer/report.md) includes an [attempt log](../reports/microinfer/additional.json). Run `python -m ledgerlens.native_report --check` for an offline replay. The integration used LedgerLens [170e85f](https://github.com/NullInTheHead/ledgerlens/tree/170e85f) and the native Qwen streaming implementation from [7343d9a](https://github.com/NullInTheHead/microinfer/tree/7343d9a) on 24 December 2026. The [weight preparation script](https://github.com/NullInTheHead/microinfer/blob/7343d9a/tools/fetch_qwen.sh) pins the upstream revision and file digests.

Use `python -m ledgerlens.microinfer --run --engine ../microinfer --additional` for exactly the next 20 manifest-ordered development PDFs after 000–002. These are 004–012, 014–022, 024 and 025. The three intervening JPEGs are excluded because this follow-up isolates extraction from scanner quality. The original three cases are excluded because they informed the integration.

The prompt, header window, schema, unique-source requirement, 40-token ceiling, two-thread setting and default 45-second attempt limit remain as in the header-only follow-up. The larger batch has a 480-second shared deadline and 22 launches including retries. The denominator includes failed cases and any cases without remaining budget. The comparison uses the existing exact-label reader with the same two-field check and prompt visibility constraint. The rules reader proposes both header values from printed labels without calling a model. We report both source-grounded fields correct together, individual correctness after withholding failed pairs, review count, failure reasons and elapsed attempt times. This is a development-only check on one narrow synthetic header format.
