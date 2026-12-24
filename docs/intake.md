# Import a folder into the local review desk

Use synthetic samples only. This explicit command adds screening results to the local SQLite desk. No new web endpoint is involved. It does not publish the inputs, contact a model provider, approve payments or revisit earlier reviews.

## Try one batch

From the repository root, activate the Python 3.13 environment described in the [README](../README.md). Generate the synthetic development vocabulary if it is absent. The example below selects development invoice 026, outside the initial 26-record demo.

```sh
python -m ledgerlens.synthetic
mkdir -p data/inbox
cp data/dev/026.pdf data/dev/bank.csv data/inbox/
python -m ledgerlens.intake data/inbox --timeout 60
python -m uvicorn ledgerlens.web:app --host 127.0.0.1 --port 8764
```

Open [the desk](http://127.0.0.1:8764/) and use Shadow mode to see proposals as well as reviews. If a server is already running, refresh its inbox. An invoice already present in the desk keeps its original evidence and audit trail. The CLI never feeds these files into the experiments.

Put each batch in a separate folder. Only direct children are processed. Every new invoice is matched against that batch's accepted statements. Without a statement, new invoices require review. Previous statements are not implicitly reused. Include the same CSV again if appropriate. An exact content duplicate does not add a second transaction record. A repeated invoice is skipped before decoding. The earlier decision remains unchanged even if the bank file changes.

## Statement formats

Use UTF-8 CSV with headers, optionally a BOM. Columns can appear in any order. Header matching ignores capitalization and surrounding spaces. Choose one complete format per file.

| Format | Required header | Date | Money |
|---|---|---|---|
| Normalized | `ref,day,paise,narration,direction` | YYYY-MM-DD | Positive integer paise |
| Split | `Reference,Date,Debit,Credit,Narration` | DD-MM-YYYY | INR in exactly one amount column. Leave the other empty. |
| Typed | `Transaction ID,Transaction Date,Type,Amount,Description` | YYYY-MM-DD | Positive INR |

Direction can be DR, CR, debit or credit. INR amounts accept plain digits and up to two decimals. The adapters reject signs, grouped thousands, exponential notation, impossible dates, missing descriptions, blank references, extra columns and duplicate references. One malformed row rejects the whole statement. A later statement overlapping an earlier reference in the same batch is rejected.

## Boundaries and failures

* A batch may contain up to 32 entries, 32,000,000 input bytes and 2,000 accepted bank rows. Each regular file is limited to 6,000,000 bytes. The importer rejects symbolic links and special files. A file's signature or statement headers determine its type.
* Each PDF, PNG or JPEG runs in a separate decoder process. The timeout covers Python startup, PDF decoding, OCR and rendering. It defaults to 60 seconds, with an upper bound of 300. The existing parser enforces up to five unlocked PDF pages and a 12-megapixel image limit. A timeout terminates the child and discards staged evidence. This isolates the decoder and limits its runtime. The application still requires a trusted local environment. The timeout does not cover classification, matching or database writes.
* Exit 0 indicates a successful batch, including already-seen files. Exit 1 means a rejected input. Any rejection except an exact duplicate disables automatic matching for the entire batch. Valid invoices still enter the desk for review. Exit 2 means the command could not run, such as a missing development vocabulary, an invalid folder or an unavailable database.
* Output includes a run ID, counts and rejection codes keyed by one-based position in filename order. It excludes names, paths, values and source text. The transaction count is the number in scope, including previously stored statements repeated in this batch.

## Inspect a decision

The [additive migration](../ledgerlens/intake_v1.sql) runs on startup against `data/review.sqlite`. It preserves the existing documents and audit triggers. To list imported documents and their evidence directories, use this read-only query.

```sql
SELECT m.run, f.doc, f.format, f.original_path, r.commit_id
FROM intake_members AS m
JOIN intake_runs AS r ON r.id = m.run
JOIN intake_files AS f ON f.sha = m.sha
WHERE f.doc IS NOT NULL
ORDER BY m.run, f.doc;
```

* `intake_runs` records UTC start time of the database transaction, schema version, available Git revision, policy, dependency versions, code digests and a digest of the development vocabulary sources.
* `intake_files` and `intake_members` connect source digests to runs and document IDs. `intake_transactions` stores normalized transactions once per statement. `intake_rejections` records file positions and reason codes. Existing `documents` and `audit` retain the decision evidence and later human actions.
* Each accepted file has an owner-only directory at `data/intake/<sha256>/`. Stored copies are read-only. The source folder is never modified. A database failure after a successful filesystem rename can leave an unlinked copy. A retry verifies its digest before reuse.
* For invoices, `original` holds the exact bytes, `page-N.png` holds the one-based preview and `document.json` holds zero-based source spans, normalized bounding boxes and confidence. `pages.json` records page sizes, mean span confidence, the fraction below 0.8 and PDF text-layer words when available. OCR uses RapidOCR line and table spans. Text-layer confidence defaults to 1.0 and does not measure factual correctness. The desk still renders previews from the original.
* Accepted evidence and SQLite contain the full local source data. Read-only files and Git exclusions do not provide encryption. The folder importer is for trusted synthetic demonstrations on macOS or Linux. Its storage and timeout guarantees apply only to this command.

## Checks

```sh
python -m pytest tests/test_bank_csv.py tests/test_intake.py tests/test_review_reasons.py tests/test_web.py
```

The tests use isolated temporary databases. They cover misnamed files, immutable evidence, repeat imports after a review, invalid CSV rows, a real child-process deadline, mixed valid and rejected batches, and individual review reasons. Image metadata tests use deterministic OCR spans to avoid requiring model execution. The separate pipeline suite contains a real skewed OCR check.


## Local web uploads

New browser uploads use the same isolated PDF and OCR decoder with a 60-second deadline. The temporary directory is discarded on failure. Rejections log a fixed reason code without including names, locations or document text. A successful upload saves the original, page images, positions and reading quality under a content digest. Opening its preview reuses the saved PNG. Documents stored by older versions and generated seed records continue to use the original preview path.

Newly seeded and uploaded records include the policy digest, source file digests, package versions, classifier details, statement digest and a Git revision when available. A container without Git still records source digests. The local classifier uses no language model prompt. Imported records link to a batch run with the corresponding metadata. Earlier audit entries are preserved. The deadline covers decoding, OCR and initial rendering. Classification and matching are measured separately.
