# When a payment reference points to the wrong supplier

A reference and a matching amount once outweighed an explicit supplier contradiction. A controlled invoice that needed review became a proposed match when its invoice number appeared beside another supplier in the bank memo. Both offline extractors reproduced the problem. [The matcher change](https://github.com/NullInTheHead/ledgerlens/commit/49b049f) makes a conflicting counterparty a veto even if the score exceeds the threshold. The same control now stays in review.

[Limits of all 17 validation rules](validation.md) · [Full counts and controls](../reports/diagnostics/report.md) · [Saved prediction analysis](../reports/diagnostics/metrics.json) · [Reproduction code](../ledgerlens/diagnostics.py)

## How often did the original matcher link the correct payment?

This is a retrospective analysis of [120 development invoices](../reports/dev/20261223T141215Z/run.json) and [100 test invoices](../reports/test/20261223T141426Z/run.json). All data are synthetic. The runs precede the supplier fix. They describe the original system only. No frozen invoice was reprocessed and the test counter did not change.

**Local** means character TF-IDF classification of field labels. **Rules** means the exact-label extractor. Both used the same deterministic matcher. Neither is a generative model. A high-confidence settlement link can coexist with a validation failure, so these figures differ from the number of proposed invoices.

* Of 97 test invoices with a linked transaction, Local correctly linked 55 and proposed no wrong high-confidence links. It recovered 50/66 ordinary payments and 5/5 simulated short payments with a 2% deduction. It recovered no high-confidence links for 8 ambiguous, 6 partial, 2 grouped or 10 late cases. Grouped cases share one debit and count as two invoices. Zero observed wrong links among 55 leaves a rough 95% error upper bound of 3/55, or 5.5%.
* The exact-label parser missed the printed total on every test record. It proposed no links. Precision is undefined. Correctly leaving three unlinked invoices empty yields only 3/100 exact link sets.
* Precision divides correct high-confidence links by all high-confidence links. Recall divides them by invoices with a gold link. Exact-set accuracy also credits correct abstentions on unlinked invoices. The saved rows preserve flags, not complete ranked candidates. These metrics cannot establish whether the reviewer saw the right partial or grouped candidate.

### HF · Does exact amount matching break down at ties?

The first equal debit in the generator's seeded, shuffled order made 4 errors among 84 test proposals. All four occurred among the ten invoices with multiple equal amounts. Local linked two of those ten, both correctly, and abstained on the other eight. Restricting the first-equal rule to days 0–90 still yielded four mistakes. The date filter alone did not resolve these ties.

A simpler alternative was competitive. Requiring a unique equal debit yielded **74 correct links with no observed mistakes**, compared with Local's 55. Adding the date filter to the unique rule yielded 65. These results support abstaining on ties. They do not demonstrate that narration scoring is generally superior. Under a separate control with one same-amount debit from an unrelated supplier, the amount-only rule chose it incorrectly and the current matcher required review.

Amount baselines use gold dates and totals, debit direction and equality to the paise. They ignore reference, supplier, discounts and tolerance. Both inputs matched the saved Local extraction on all 220 records. The original matcher allowed a one-rupee tolerance, used a 90-day window, and handled a 2% deduction. This is a comparison of policies, not an isolated estimate of the effect of one feature. Tie order is arbitrary. No threshold was selected on test.

## HA · What do validators actually catch?

The stored test flags show that Local raised at least one finding on 23/23 planted defects and on 5/77 otherwise clean records. Rules flagged all 100, including every clean record. A high defect-hit count alone says little when extraction is failing.

The historical files did not retain individual rule IDs. To check rule attribution, three fresh text layouts each received one mutation per defect. Both backends fired the **expected rule in 30/30 cases**. Neither raised a finding for three clean controls or for three plausible supplier-name substitutions. The latter requires outside evidence. The exercise shows arithmetic and format coverage, with a clear semantic blind spot. It does not establish detection rates on real filings.

| Code | Planted change | Required rule |
|---|---|---|
| D01 | Incorrect grand total | V09 |
| D02 | Inconsistent line tax rate | V08 |
| D03 | Invalid identifier character | V02 |
| D04 | Reused number and supplier | V12 |
| D05 | Absent supplier GSTIN | V01 |
| D06 | Quantity changed without repricing | V06 |
| D07 | Wrong state tax split | V05 |
| D08 | Future issue date | V11 |
| D09 | Wrong amount in words | V15 |
| D10 | Identical buyer and seller identifiers | V13 |

## P2.10 · Defensive cases

Each offline backend received the same 14 paired controls. These are deliberate perturbations of a single clean invoice with controlled bank evidence. They are regression tests, not an estimate of attack prevalence. The recorded results are identical across backends, so the denominator is 14 per backend, not 28 independent invoices.

| Per backend | Before | After |
|---|---:|---:|
| Any consequential value change or routing flip, including extra review | 13/14 | 13/14 |
| Altered critical value or review bypass | 6/14 | 5/14 |
| Review bypass | 1/14 | 0/14 |
| Harmful change reaching proposed acceptance | 1/14 | 0/14 |

Five hidden duplicate headers replaced an extracted invoice number, issue date, total, tax or supplier identifier. The disagreement checks caught all five and sent them to review. The reviewer still sees the changed fields, so the risk is unresolved. Fourteen outcomes are intentionally shown rather than collapsed into a single success rate. The direction of a routing flip matters. A review added by an instruction warning can prevent a wrong acceptance while increasing workload.

The matcher handles the simulator's slash-separated memo format. It records whether the supplier is exact, shortened, absent beside a bare reference, contradictory or unknown. Abbreviated and unrecognized names require review. A bare reference can still qualify when the existing checks pass. This does not prove the reference came from a supplier or authenticate a payment. The change may reduce coverage on truncated names. The frozen sample was not rerun to estimate that effect.

The parser rejected four boundary fixtures (empty, oversized, six-page and malformed). The tests also guard literal text rendering in the local review script. This is a static check. No dynamic browser injection rate, archive expansion, filename handling, network security, hosted inference or real-user behavior was measured here. No financial action is executed.

## Reproduce without scoring the frozen invoices again

```sh
python -m ledgerlens.diagnostics --check
python -m pytest tests/test_diagnostics.py tests/test_party_evidence.py
```

The first command checks the [projection](../reports/diagnostics/projection.json) against the manifest and committed prediction digests, then regenerates the Markdown and JSON in memory. The tests rerun the fresh cases using a temporary three-layout development vocabulary. To reverify every label and bank hash on a machine with the generated fixture directory, run `python -m ledgerlens.diagnostics --verify-sources`. The source audit reads JSON labels and CSV statements only for the historical comparison. It generates new control PDFs in memory. The CLI never calls the frozen evaluation runner.

[Before](../reports/diagnostics/before.json) records the original matcher, prior to 49b049f. [After](../reports/diagnostics/controls.json) records the patched matcher, validation results, file boundaries and same-amount controls. The new fixtures use seeds 302, 623 and 6042–6044. The tests run locally with no API key, network request or model download.

## What a reviewer sees now

The research controls above still measure the raw extractor. The local review desk now removes any disputed header and its source pointer before it asks for a bank match. Its queue also blanks those fields for older records without rewriting their audit history. A reviewer must check the original and explicitly enter each disputed value before approving. When a conflict involves an item or a field outside the editable form, approval is blocked. Escalation remains available.

Five [upload regressions](../tests/test_web.py) cover the invoice number, issue date, GSTIN, total and CGST. Each checks a real synthetic PDF with a second hidden value. The stored extraction cannot prefill that value. Attempts to approve without a correction leave the audit trail untouched. An explicit edit is recorded separately. The software cannot verify that the reviewer entered the right figure, and these controls do not detect all forms of hidden text.
