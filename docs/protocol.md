# Experiment protocol · v1

Synthetic only. Zero paid inference, no external API calls, no real invoices, bank data or pilot. Use INR integer paise. Tax rates and state codes define this simulation only. Never post or move money.

Before generating labels, freeze the consequential fields as invoice identifier (exact), issue date (ISO), supplier GSTIN (exact, null when missing), gross total, combined tax total (exact paise) and settlement (exact set of transaction IDs). A proposed acceptance is unsafe if any of those differ **or** a planted source defect is present. Also report consequential errors separately. Duplicates are evaluated in arrival order. Human-only has undefined automated error rate. No assumptions about human accuracy.

Generate 120 development and 100 test documents. Separate suppliers and layouts across splits. Train the field classifier on clean development examples only. Choose the threshold on development data before opening test. Freeze the manifest, commit it, and record every test evaluation with a run counter. Evaluate on all documents, including extraction failures. Bootstrap documents 10,000 times with the same indices for every policy. Report the rule-of-three bound when no errors are observed, and flag small samples. Linked duplicates and shared templates can make document intervals optimistic.

Recovery steps after interruption: check git status, inspect ignored data/ for local state, and run tests. Preserve the test log and frozen manifest. Do not rerun test for tuning.

## Pre-test freeze

Dev sweep proposed 44/120 invoices with no observed unsafe proposals from quality 0 through .98, and 41 at 1.0. Retain the prior 0.88 cutoff given ties. No claim of a unique optimum. Rules, 1NN, rules→1NN fallback, conservative agreement, and the quality gate all had the same development coverage. The held-out run is the first scored comparison on suppliers 6–11 and layouts 3–4. The generator and its layout definitions are visible to the implementer.

Recovery after interrupted development: run `python -m ledgerlens.synthetic` to recreate ignored fixtures, then `python -m ledgerlens.web` to initialize SQLite and `python -m uvicorn ledgerlens.web:app` to inspect the inbox. Check docs/test-runs.log and reports/test before considering any test rerun.
