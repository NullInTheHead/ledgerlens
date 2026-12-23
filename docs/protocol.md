# Experiment protocol · v1

Synthetic only. Zero paid inference, no external API calls, no real invoices, bank data or pilot. Use INR integer paise. Tax rates and state codes define this simulation only. Never post or move money.

Before generating labels, freeze the consequential fields as invoice identifier (exact), issue date (ISO), supplier GSTIN (exact, null when missing), gross total, combined tax total (exact paise) and settlement (exact set of transaction IDs). A proposed acceptance is unsafe if any of those differ **or** a planted source defect is present. Also report consequential errors separately. Duplicates are evaluated in arrival order. Human-only has undefined automated error rate. No assumptions about human accuracy.

Generate 120 development and 100 test documents. Separate suppliers and layouts across splits. Train the field classifier on clean development examples only. Choose the threshold on development data before opening test. Freeze the manifest, commit it, and record every test evaluation with a run counter. Evaluate on all documents, including extraction failures. Bootstrap documents 10,000 times with the same indices for every policy. Report the rule-of-three bound when no errors are observed, and flag small samples. Linked duplicates and shared templates can make document intervals optimistic.

Recovery steps after interruption: check git status, inspect ignored data/ for local state, and run tests. Preserve the test log and frozen manifest. Do not rerun test for tuning.
