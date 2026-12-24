# Routing experiment protocol

This extends the six-policy settlement experiment. Its original data, metrics and decision log stay frozen. Here we use a second synthetic cohort with 20 development and 100 test invoices, distinct from the original files by SHA-256. The generator reuses layout families, supplier names and numbering conventions. This tests repeatability on new values within a simulation. It cannot establish transfer to unseen real suppliers.

## Inputs and request budget

- The cohort pins the OCR and PDF spans, read times, labels and simulated bank data. Recreate the document bytes with the seeds in route_data.py. Timings and OCR can vary. The inference runner reads only the document side of the pinned fixture. Labels and bank transactions stay offline.
- Compare exact rules, Qwen2.5 1.5B Instruct Q4_K_M and Gemini 3.5 Flash Lite. All read the same candidate lines and share deterministic line-item parsing. A model selects 13 field positions and one confidence rating. Zero denotes a missing field. Keep the first occurrence of duplicate lines and shuffle deterministically. The second Qwen reading reverses their order. This is a sensitivity check, not independent training.
- One optional development comparison adds the rendered synthetic page(s) to the text for the first four documents. Every image must match the pinned source digest before rendering.
- The primary study needs 120 hosted calls, plus four for the image comparison. Allow at most one retry after an invalid structured output. Hard cap 248 requests, one cache shared across routes. Planning allowance per request is 1,024 text input tokens plus 128 output tokens, with image tokens extra. Paid usage is prohibited. Use only the previously selected free project. Stop on client or quota rejection. Keep server failures as missing predictions and send them to review. Never send user documents.

## Policies and thresholds

Use the common validator, matcher and shadow decision policy. R0 always reviews. R1 uses rules. R2 uses Gemini. R3 uses the first Qwen reading. R4 starts with Qwen and escalates on invalid output, conflicts or a non-informational validation finding. R5 also escalates if the two Qwen readings differ on invoice number, date, supplier GSTIN, total or aggregate tax, or either reading is invalid. R6 uses R5 with the development-selected quality floor and match margin. A separate rules-first baseline escalates on the R4 criteria. Compute final links and duplicate checks using the selected extractions for that policy only. Never incorporate an unrequested hosted answer in a policy's evidence.

Sweep OCR quality floors 0, 0.88, 0.95, 0.99 and match margins 0.05, 0.10, 0.20 on development. Among configurations with zero observed unsafe proposals choose maximum coverage, breaking ties in favor of higher quality floor then wider margin. If none qualify, use review only. Freeze the choice and code before evaluating test labels.

## Outcomes

- The original unsafe criterion applies. Any critical field discrepancy, settlement discrepancy or planted defect makes a proposal unsafe. Coverage is proposals divided by invoices. Automated error rate (AER) is unsafe proposals divided by proposals, undefined for zero proposals. Also report wrong proposals per 1,000 invoices and the rule-of-three upper bound for zero events.
- Use 10,000 paired document bootstrap samples with seed 120. Compare each route against R2 and R3. Report simulated requests (including malformed retries), tokens and estimated sequential latency from cached attempts plus ingestion. Exclude queueing, model startup and shared deterministic parsing, validation and matching. Prices are zero on the selected tier. Request count is a volume proxy, not a monetary saving.
- For HB compare error on a common number of proposals by taking the first min(counts) in fixture order. This fixes coverage, not case mix. For HC compare R4 to R2. For HD compare disagreement and confidence as predictors of any critical extraction error, excluding malformed answers for the confidence comparison. Record missing cases and calibration bins. Avoid generalizing zero events.
- Score the held-out results once with an explicit flag. Subsequent offline checks replay identical inputs and must reproduce all published outputs. Keep the original settlement results separate.
