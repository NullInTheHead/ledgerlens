# What does a second model buy?

This is a separate synthetic replication with 20 development and 100 test invoices. The original settlement study remains frozen. No payment was authorized.

[Protocol](protocol.md) · [Run manifest](run.json) · [Per-invoice results](test.json) · [Development sweep](freeze.json) · [Saved responses](test-readings.json)

![Routing coverage and request volume with uncertainty](routing.svg)

## Held-out decision outcomes

| Policy | Proposals | Coverage (95%) | Unsafe | AER | Upper bound if zero | Calls |
|---|---:|---:|---:|---:|---:|---:|
| R0 · Human review | 0 | 0.0% (0.0%–0.0%) | 0 | — | — | 0 |
| R1 · Exact labels | 0 | 0.0% (0.0%–0.0%) | 0 | — | — | 0 |
| R2 · Gemini | 21 | 21.0% (13.0%–30.0%) | 0 | 0.0% | 14.3% | 100 |
| R3 · Qwen | 0 | 0.0% (0.0%–0.0%) | 0 | — | — | 0 |
| R4 · Validation fallback | 21 | 21.0% (13.0%–30.0%) | 0 | 0.0% | 14.3% | 100 |
| R5 · Plus disagreement | 21 | 21.0% (13.0%–30.0%) | 0 | 0.0% | 14.3% | 100 |
| R6 · Tuned on development | 21 | 21.0% (13.0%–30.0%) | 0 | 0.0% | 14.3% | 100 |
| Rules first · Rules then Gemini | 21 | 21.0% (13.0%–30.0%) | 0 | 0.0% | 14.3% | 100 |

AER divides unsafe proposals by proposals. A dash indicates an empty denominator or an inapplicable bound. For zero events a bootstrap cannot expose new errors. The last risk column instead shows the approximate rule-of-three ceiling. Proposals are simulations, and shared layouts limit independence.

## Work per invoice

| Policy | Calls (95%) | Reported tokens | Mean seconds (95%) | Wrong per 1,000 |
|---|---:|---:|---:|---:|
| R0 | 0.00 (0.00–0.00) | 0 | 0.10 (0.04–0.16) | 0 |
| R1 | 0.00 (0.00–0.00) | 0 | 0.10 (0.04–0.16) | 0 |
| R2 | 1.00 (1.00–1.00) | 30,683 | 7.67 (7.52–7.85) | 0 |
| R3 | 0.00 (0.00–0.00) | 0 | 9.38 (8.36–10.55) | 0 |
| R4 | 1.00 (1.00–1.00) | 30,683 | 16.95 (15.90–18.13) | 0 |
| R5 | 1.00 (1.00–1.00) | 30,683 | 24.52 (23.30–25.82) | 0 |
| R6 | 1.00 (1.00–1.00) | 30,683 | 24.52 (23.30–25.82) | 0 |
| Rules first | 1.00 (1.00–1.00) | 30,683 | 7.67 (7.52–7.85) | 0 |

Each route reuses recorded answers and pays for its own simulated calls including malformed retries. Token totals exclude unavailable counts. Actual paid spend was ₹0. Time adds document reading and selected model calls in sequence. It excludes startup, queueing, human work and deterministic checks. R0 includes ingestion only. The JSON contains paired differences against R2 and R3 from 10,000 resamples.

## Hypotheses

**HB · Equal coverage** — Equal-coverage error is undefined because a compared policy made no proposals.

**HC · Calls** — R4 used 100 requests against 100 for R2 (+0). Its paired change in coverage was 0.0% (0.0%–0.0%). The validation fallback did not save calls.

**HD · Disagreement** — Both readings were well formed for 59 documents. AUROC needs both correct and incorrect extractions. The comparison is inconclusive.

For offline use R1 and R3 make no network calls. Review their coverage before choosing either. For a strict risk limit compare the upper bounds with the limit. The safe default remains human review when evidence is insufficient.

## Where extraction failed

Critical discrepancies before applying validation or matching include a missing value when it was present, a wrong value or a spurious value. Each invoice counts once.

| Split | Rules | Gemini | Qwen | Reordered Qwen |
|---|---:|---:|---:|---:|
| Dev | 0 | 3 | 20 | 20 |
| Test | 100 | 15 | 100 | 100 |

On the first four development invoices, Gemini matched all critical fields for 2/4 using text and 2/4 with the synthetic page added. Both arms select text spans. Four cases cannot establish a multimodal advantage.

R6 used the development choice `{'quality': 0.99, 'margin': 0.2}`. Confidence is self-reported on 0–10 and covers only pairs of well-formed outputs.

| Confidence | Invoices | Critical errors | Observed accuracy |
|---|---:|---:|---:|
| 0–3 | 51 | 51 | 0.0% |
| 4–6 | 1 | 1 | 0.0% |
| 7–8 | 1 | 1 | 0.0% |
| 9–10 | 6 | 6 | 0.0% |

## Limits

These are new values from familiar simulation families. Rows, taxes and currency share deterministic code. No arm independently transcribed entire tables. Identical prompts with reversed line order test order sensitivity. They do not provide an independent second model. No pilot or real financial data enters this comparison.
