# Follow an invoice through the local desk

Select **View trace** beside the supplier, then switch between **Active work** and **Elapsed**. Close with Escape. The reviewer shortcuts are inactive while this dialog is open. After a decision, reopen the trace from **History** to see the recorded action. Use **Save JSON** to inspect a redacted snapshot.

![A development scan showing eight measured stages and a pending review](trace.png)

## What the numbers mean

The local desk records eight child spans in a single document trace. Reading includes text extraction or OCR. Browser uploads and folder imports include decoder startup and preview generation. Demo seeding can reuse cached evidence, so the scan above is unsuitable as a cold OCR speed measurement.

Both extraction backends run for comparison. Each gets a bank match and validation pass. The quality gate uses the classifier result. Findings include informational checks. Review reasons count distinct policy codes. Candidate count refers to the shortlist displayed by the desk.

* **Active work** sums the eight measured durations. Each bar shows that stage's share of the sum.
* **Elapsed** starts at reading and ends after routing. Each bar starts at its measured offset. Batch work on other documents, lock waits and setup can leave large gaps. Initial HTTP transfer, database persistence and subsequent human review are outside this interval.
* **Policy time** is the historical estimate for reading and the selected backend. It excludes the comparison pass and the gate itself. Older records only have this timing. Reopening or reseeding them preserves their original evidence.
* **Human review** shows time from the browser's reported open event to the recorded action. It can include idle time or clock skew. It cannot establish actual reviewer effort.

## Storage and privacy

The desk uses local structured spans. There is no external collector or automatic export. Each successful new seed, upload or folder invoice stores a random 128-bit trace ID and 64-bit root and child IDs inside its SQLite evidence in the same transaction as the initial audit entry. Child offsets and durations are integer microseconds from the process monotonic clock. Every child belongs to the one enclosing root. A rejected upload never acquires a document trace.

`GET /trace/{key}` joins this evidence to the last human action. A strict schema limits output to timings, random IDs, categorical outcomes and counts. It omits source digests, document keys, invoice and bank values, quotes, file paths, raw errors, edits and actor names. An unexpected span attribute returns a generic error. The trace ID and timing pattern can still link two exports. Treat snapshots as local diagnostics.

The ordinary review endpoints and SQLite database still contain full evidence. Use trusted synthetic fixtures on loopback only. A redacted trace does not provide authentication, encryption or anonymization of the desk itself.

## Verification

`python -m pytest tests/test_web.py tests/test_intake.py` covers ordered spans, unknown attributes, the legacy fallback, duplicate replay, batch imports and reviewer redaction. The container smoke test compares the trace before review and after replacing the container.
