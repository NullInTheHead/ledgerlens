# LedgerLens

A matching amount is a clue. It can still be the wrong debit. LedgerLens lets a reviewer trace extracted invoice fields back to the original page, check the arithmetic and decide which bank transaction fits.

[**Try the review desk**](https://huggingface.co/spaces/NullInTheHead/ledgerlens) · [Captioned walkthrough](docs/demo.mp4) · [Technical report](docs/technical-report.pdf) · [Portfolio case study](https://nullinthehead.github.io/DA-Portfolio/projects/ledgerlens/)

[![tests](https://github.com/NullInTheHead/ledgerlens/actions/workflows/tests.yml/badge.svg)](https://github.com/NullInTheHead/ledgerlens/actions/workflows/tests.yml) [![container](https://github.com/NullInTheHead/ledgerlens/actions/workflows/container.yml/badge.svg)](https://github.com/NullInTheHead/ledgerlens/actions/workflows/container.yml)

## Follow one invoice

Open **Skewed scan**, select **Total** and inspect the highlighted source. Check the proposed debit, record a decision and open **History**. The software never initiates a payment.

| Where to run it | What you can do |
|---|---|
| [Public preview](https://nullinthehead-ledgerlens.static.hf.space/) | Review 26 precomputed synthetic invoices. Changes stay in the tab until reset or reload. |
| [Local desk](#start-the-review-desk-with-docker-compose) | Upload a document, run OCR and retain the review history in SQLite. [Python setup](#run-the-review-desk-with-python) is also available. |
| [Read-only preview](docs/preview.md) | Show three temporary synthetic examples behind a local password, with editing and uploads disabled. |

## When does it ask for help?

On a [frozen set of 100 synthetic invoices](reports/test/20261223T141426Z/report.md) from unseen suppliers and layouts, the classifier proposed **38 for acceptance** and routed **62 to review**. The 95% bootstrap interval for coverage was 29%–47%. No unsafe proposals were observed among those 38. The approximate upper risk bound is still 7.9% by the rule of three. Real-world accuracy and review time are unknown.

In a [separate full-invoice study](reports/routing/report.md), the fallback policy escalated all 100 documents. Gemini alone and all four fallback policies proposed the same 21 invoices. Twelve hosted requests failed. Adding Qwen raised estimated mean processing time from 7.67 to 16.95 seconds. Different cohorts prevent a direct comparison with the 38 proposals above.

The [public layout study](reports/public/report.md) found that exact-span F1 for an experimental classifier dropped from **94.7%** on familiar layouts to **5.1%** on unseen layouts. A [native MicroInfer experiment](reports/microinfer/report.md) recovered number and date on 20/20 additional single-page development PDFs. Exact-label rules did equally well and every case still required review.

[Decision rules](#how-a-decision-is-made) · [Trace a document](docs/tracing.md) · [Verify the results](#verify-the-results)

![Synthetic invoice with the selected total highlighted, validation findings and bank evidence](docs/review.png)

[Three-minute captioned walkthrough](docs/demo.mp4) · [Analysis](docs/results.md) · [Protocol](docs/protocol.md) · [Development report](reports/dev/20261223T141215Z/report.md) · [Frozen test report](reports/test/20261223T141426Z/report.md)

## Start the review desk with Docker Compose

```sh
docker compose up --build --wait
```

Open [the review desk](http://127.0.0.1:8764/). The image seeds 26 synthetic
invoices. The first build downloads dependencies. The application runs locally
as an unprivileged user with a read-only root filesystem and a writable data
volume. No account, API key or external database is required.

Run `docker compose down` to stop. The named volume keeps decisions, synthetic
documents and uploads across container replacement. A later image build does
not overwrite existing fixtures. Use a separate Compose project name for a fresh
demo. The [Linux smoke test](.github/workflows/container.yml) creates a decision,
replaces the container and checks the audit history.

## Run the review desk with Python

Tested on macOS with Python 3.13. Install the dependencies once. Local processing uses the ONNX models packaged with RapidOCR. No API key is required.

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m ledgerlens.synthetic
python -m ledgerlens.web
python -m uvicorn ledgerlens.web:app --host 127.0.0.1 --port 8764
```

Open [localhost:8764](http://127.0.0.1:8764/). The first launch can take time while it reads scanned samples. The seed command inserts the first 26 development invoices and preserves existing decisions. Try these examples.

* Select **INV-2303**. Click Total to highlight OCR evidence on the skewed scan. Compare the read quality with the failed table checks.
* Search **INV-2314**. Compare the two records, then filter for duplicate suspects to isolate the later invoice.
* Choose **Shadow** to include proposed acceptances. Search **INV-2301**, inspect the matched debit and approve the synthetic invoice. The **History** filter shows the recorded action. Alt+1 through Alt+4 select duplicate, escalate, reject and approve.
* Add a locally generated PDF, JPEG or PNG from the development set, up to 6 MB. New uploads are checked against the demo statement and previous extractions for duplicates and grouped debits. An identical file opens its existing record, even after review. Later uploads never rewrite earlier proposals.

Use only trusted synthetic examples. Run on loopback. The standard desk has no authentication, encryption or production sandbox. Inputs, cached OCR and reviewer edits remain in the ignored local data directory. The application displays a simulation of accounting checks. It cannot authenticate suppliers, assess tax compliance or certify that a payment settled an invoice.

For a folder of synthetic invoices and a matching CSV statement, follow the [batch intake guide](docs/intake.md). It describes the three supported statement formats, how to inspect a run and what happens when a file is rejected. Browser uploads and folder imports run the decoder in a separate process with a 60-second default deadline.

## Show a read-only preview

For a local walkthrough, run `python -m ledgerlens.preview` and choose a temporary passphrase at the hidden prompt. The [preview](docs/preview.md) serves three fresh synthetic invoices on loopback. Every asset requires authentication. The preview cannot open your existing desk, receive uploads or record reviews.

## Inspect a document trace

Select **View trace** beside a supplier in the local desk. Switch from **Active work** to **Elapsed** to see where a batch spent time between processing stages. Use **Save JSON** for a redacted snapshot or **Save OTLP** for an offline OpenTelemetry file with fresh identifiers. The [trace guide](docs/tracing.md) explains timing boundaries, privacy and compatibility with existing records.

## Try a native model backend

The [optional MicroInfer reader](docs/microinfer.md) runs Qwen2.5-0.5B-Instruct INT8 through a C++ process with timeouts, bounded retries and source checks. After three development examples exposed schema and repeated-header failures, the revised reader recovered both invoice number and date on [20 additional synthetic text PDFs](reports/microinfer/report.md). Exact-label rules also recovered all 20 pairs. The model added no coverage on these familiar headers. Every case still required review. This separate command cannot change desk decisions or earlier benchmark results.

## How a decision is made

1. **Read** the PDF text layer and bounding boxes. Fall back to RapidOCR on image pages. Each parsed header and total retains a page, bounding box and source quote.
2. **Assign labels** with exact development headers or a character TF-IDF nearest-neighbour classifier. Parse amounts as integer paise. Keep absent fields null. The classifier only learns header vocabulary. Table parsing is deterministic.
3. **Validate** against [seventeen checks](docs/validation.md), including duplicate suspicion, per-line arithmetic, totals, supplier identifier format and support in the source. The rate list, state subset, date and tolerances in [policy.json](ledgerlens/policy.json) are simulation parameters.
4. **Match** against debits within 90 days. Show contributions from amount, reference, supplier and timing. Exact amounts alone cannot pass. Ambiguous, partial and grouped payments go to review.
5. **Route** to proposed acceptance or review. The UI uses the quality gate. SQLite stores the initial evidence and append-only review actions. Corrected values are logged separately and do not rerun the policy.

### A matching failure worth reproducing

When two debits had the same amount, choosing the first could pick the wrong supplier. In the frozen test set, four of ten such ties produced a wrong amount-only selection. The simpler rule of accepting only unique amounts was competitive. [Matching diagnostics](docs/diagnostics.md) break down the alternatives by payment type and describe a later fix for contradictory supplier names. The local desk now blanks disputed headers before matching and requires the reviewer to resolve them before approval. The original study figures stay frozen.

## Verify the results

Run the same checks as CI. The report checker rebuilds the two Markdown tables, SVG figures, confidence intervals, paired differences and headline figures from saved per-document predictions. It never opens the frozen test invoices or runs OCR.

```sh
python -m pip install ruff==0.17.8 opentelemetry-proto==1.46.2
ruff check .
ruff format --check .
python -m pytest
python -m ledgerlens.check_reports
python -m ledgerlens.llm_report --check
python -m ledgerlens.llm_comparison --check
python -m ledgerlens.gemini_report --check
python -m ledgerlens.header_report --check
python -m ledgerlens.public_report --check
python -m ledgerlens.diagnostics --check
python -m ledgerlens.native_report --check
python -m ledgerlens.routing --check
```

## Reproduce the experiments

```sh
python -m ledgerlens.evaluate
```

The generator recreates 120 development and 100 test examples. It checks the bytes of documents, labels and statements against committed manifests. PDF rendering and JPEG encoding may differ between library versions or platforms. Investigate a manifest mismatch before evaluating.

The [frozen evaluation](reports/test/20261223T141426Z/run.json) used commit `7759e9d`. Current code also routes grouped transactions with explicit invoice references to review and handles missing duplicate identifiers more conservatively. To replicate the original experiment use a separate checkout at that commit and run `python -m ledgerlens.evaluate --split test --allow-test`. This deliberately appends a line to [the test log](docs/test-runs.log). A run folder contains config and commit metadata, per-document error flags and routing decisions, timing, intervals, paired comparisons and a figure. Use development data for tuning.

The MIT license applies to the code in this repository. Third-party dependencies and model weights retain their own licenses.

## Optional local language model experiment

The [Gemma 3 1B challenge](docs/llm-protocol.md) tests extraction of six source positions from 20 new synthetic invoice excerpts. It compares an exact-label parser, a local model and a rules-first fallback. Each field must point to evidence, and inconsistent amounts force review. This is separate from the 100-document estimate above. The web console never sends uploads to an LLM.

[The offline experiment](reports/llm/report.md) found no gain from the model. The exact parser recovered 96 of 120 positions, Gemma recovered 23, and the fallback recovered 65. Both exact labels and fallback proposed eight excerpts. Nineteen model responses assigned the same source line to multiple fields. One pointed past the end of the excerpt. This finding applies to this prompt, model and stress set.

The [exploratory Qwen2.5 1.5B follow-up](reports/qwen/report.md) reused the same 20 excerpts, scoring 26/120 positions and zero fully correct documents. Neither model added a proposal beyond the eight from exact labels. The [follow-up protocol](docs/qwen.md) includes the model source and reproduction steps.

Use a local llama.cpp server binary and the pinned GGUF weights. No cloud account or metered API is involved. The runner handles startup and teardown, uses one CPU thread, and checkpoints each response under `data/llm/`.

```sh
python -m ledgerlens.llm_challenge --run-local
python -m ledgerlens.llm_report --predictions data/llm/*/predictions.json
```

## Hosted comparison

The [100-excerpt comparison](reports/headers/report.md) tests whether a hosted
model helps when invoice labels change. Gemini recovered **576 of 600**
positions, including 120/120 under renamed labels. Exact labels recovered
480/600. Four service failures count as 24 misses. The validator proposed
60 excerpts with Gemini and 40 with exact labels. No unsafe proposal was
observed in either group. The interval for Gemini still extends to 6%.

Checking exact labels first would have saved **40 of 100 hosted calls**
while preserving the same proposals in an offline replay. The experiment
sent all 100 synthetic cases, including those the rules could handle. These
are generated text excerpts with five repeated patterns. They measure field
selection separately from the PDF, OCR and bank matching evaluation.

The [initial Gemini 3.5 Flash-Lite follow-up](reports/gemini/report.md) used only the same
20 synthetic text excerpts. It recovered 114 of 120 field positions, including all 24
renamed fields. Nineteen requests succeeded. The last returned HTTP 503 and counts
as six misses. Twelve documents passed validation, compared with eight from exact labels.
This is a small extraction experiment. The [protocol](docs/gemini.md) keeps hosted inference
separate from the local review desk.

## Full-invoice routing

The [registered protocol](reports/routing/protocol.md) fixes 20 synthetic development invoices and 100 held-out invoices. The [development freeze](reports/routing/freeze.json) preceded the [single test run](reports/routing/run.json). Every route shares a deterministic item parser and simulated bank matcher.

![Coverage and hosted requests under eight routes](reports/routing/routing.svg)

**21 proposals, 79 reviews.** Gemini matched every critical field on 85 test invoices. Of the 15 misses, 12 were HTTP 503s and three involved the total. Of the 85 correct readings, 32 had a high-confidence debit link. Other checks kept 11 of those in review. Coverage was 21% (95% interval 13–30%). With zero unsafe proposals in 21, the approximate upper error bound is still 14.3%.

**No request savings.** R4 used 100 hosted requests, just like R2. Both offline methods proposed zero invoices, so an error comparison at equal positive coverage was impossible. Every eligible pair of Qwen readings contained an error, leaving no correct cases for a confidence ranking. [Results and intervals](reports/routing/report.md) · [Offline reproduction and analysis](docs/routing.md)

## Run a disposable Docker session

Docker needs network access while building the image to install dependencies. Only application code, pinned requirements and fixture manifests enter the build. The build regenerates synthetic examples and seeds the demo as an unprivileged user. Do not mount personal documents into this container.

```sh
docker build -t ledgerlens:demo .
docker run --rm --name ledgerlens-demo -p 127.0.0.1:8764:8764 ledgerlens:demo
```

Visit [the loopback review desk](http://127.0.0.1:8764/). The process listens on the container interface to allow Docker port forwarding. Keep the host mapping bound to 127.0.0.1. The container has no public authentication layer. Closing the process removes the container, including any reviews entered during that session. The native Python option preserves the local database.

Container checks run on Linux x86-64. The ARM image remains untested.
