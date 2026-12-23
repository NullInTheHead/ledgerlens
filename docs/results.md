# Why an exact-label parser failed after a layout change

These findings describe the recorded [frozen run](../reports/test/20261223T141426Z/run.json). On the development split, both extractors proposed 44 of 120 invoices. On the frozen test split, the exact-label rules proposed none. All 100 invoice numbers and totals failed because the two new formats renamed those headers. Requiring agreement with the rules therefore also stopped every proposal.

The local extractor fits a nearest-neighbour index over normalized label strings from clean development templates. It compares character n-grams of length 2 through 4 using cosine distance. This handles shared fragments such as “Invoice” in “Invoice ref” and “Invoice number”. The labels come from template definitions. This is a controlled vocabulary-shift experiment, and the test layouts were authored by the same generator.

## Frozen comparison

| Policy | Proposed out of 100 | Unsafe proposals | Reading of result |
|---|---:|---:|---|
| Review all | 0 | — | No human timing collected |
| Exact labels | 0 | — | New label variants blocked extraction |
| Local classifier | 38 | 0 | 95% coverage interval 29–47% |
| Exact labels then local fallback | 38 | 0 | Every invoice fell back to the local classifier |
| Require agreement | 0 | — | The rules vetoed all local proposals |
| Local plus read-quality gate | 38 | 0 | No additional filtering at 0.88 |

For proposals, the combined error definition includes an incorrect consequential field, an incorrect settlement set or a planted defect. The paired bootstrap coverage difference between exact labels and local was −38 percentage points (95% interval −47 to −29). Identical decisions provide no evidence that fallback or quality gating improves the local classifier. The bootstrap cannot produce unseen errors. With only 38 proposals, the approximate one-sided rule-of-three upper bound is 3/38, or 7.9%. Duplicate pairs and shared layouts also violate strict independence.

## Where work remains

* **Settlement drove most exceptions.** The local route triggered 34 ambiguous-match and 11 no-match reasons. Reasons can co-occur. It found 55 correct high-confidence links among 97 invoices with links and no incorrect high-confidence links. Recall was 56.7%. Missing a link still counts against settlement accuracy even when review was the intended action.
* **Read quality missed table failures.** The classifier missed one supplier GSTIN and no other consequential scalar fields in the generated sample. Five of ten scanned invoices were proposed. Five scans and 57 text PDFs went to review. A high OCR score does not guarantee complete rows.
* **Validation traded recall for review.** At least one finding occurred on 23/23 planted defects and 5/77 clean documents. This is document-level detection. A finding can be unrelated to the planted defect. Separate unit tests check all ten defect codes against their expected rule.
* **Latency was uneven.** The local route's median was 14.1 ms with a 3.35 s p95 on a shared Apple M3 laptop. The timing adds document ingestion to the measured extraction, validation and matching stages selected for each route. Both extractors actually ran in the shared evaluation harness. The review-all row includes local preprocessing and excludes reviewer time. Startup, caching and concurrent load affect these numbers. There was no metered model usage.

## Scope

The test uses two unseen layouts, six unseen suppliers, synthetic transaction noise, a fixed date, English text, five source layouts overall and a single currency. It exercises headers and structured rows. It does not establish generalization to real invoices. Partial matches and grouped candidates remain manual. The matcher does not solve a global one-to-one assignment.

The comparison uses six offline policies. The [hosted comparison](../reports/gemini/report.md) and [public data tests](../reports/public/report.md) are separate experiments. The settlement benchmark has no hosted inference or real financial data. A real-user pilot remains open. There is no measured cost saving or human time baseline. Instructions inside documents never have a tool execution path. Twelve adversarial fixtures test suspicious text routing, including white-on-white text. A keyword filter is incomplete and cannot detect arbitrary adversarial content.

[Per-policy metrics and paired intervals](../reports/test/20261223T141426Z/metrics.json) · [Manifest](../reports/test/20261223T141426Z/run.json)
