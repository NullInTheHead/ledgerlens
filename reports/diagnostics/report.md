# Settlement and validation diagnostics

Saved predictions are from the original runs. New controls use the current matcher. See [methods and limitations](../../docs/diagnostics.md). A dash means unavailable.

## Dev settlement links

| Method | Precision | Recall | Wrong / proposed | Exact link set |
|---|---:|---:|---:|---:|
| Rules | 68/68 | 68/113 | 0/68 | 75/120 |
| Local | 68/68 | 68/113 | 0/68 | 75/120 |
| amount_first | 89/92 | 89/113 | 3/92 | 96/120 |
| amount_unique | 81/81 | 81/113 | 0/81 | 88/120 |
| dated_first | 84/87 | 84/113 | 3/87 | 91/120 |
| dated_unique | 76/76 | 76/113 | 0/76 | 83/120 |

Each cell below gives precision, recall and exact link-set accuracy, in that order. The tied-amount subset overlaps the relationship rows.

| Relationship | Local | Rules | First equal amount | Unique equal amount |
|---|---|---|---|---|
| single | 62/62, 62/76, 62/76 | 62/62, 62/76, 62/76 | 76/76, 76/76, 76/76 | 76/76, 76/76, 76/76 |
| ambiguous | —, 0/11, 0/11 | —, 0/11, 0/11 | 8/11, 8/11, 8/11 | —, 0/11, 0/11 |
| partial | —, 0/8, 0/8 | —, 0/8, 0/8 | —, 0/8, 0/8 | —, 0/8, 0/8 |
| grouped | —, 0/2, 0/2 | —, 0/2, 0/2 | —, 0/2, 0/2 | —, 0/2, 0/2 |
| tds | 6/6, 6/11, 6/11 | 6/6, 6/11, 6/11 | —, 0/11, 0/11 | —, 0/11, 0/11 |
| late | —, 0/5, 0/5 | —, 0/5, 0/5 | 5/5, 5/5, 5/5 | 5/5, 5/5, 5/5 |
| missing | —, —, 7/7 | —, —, 7/7 | —, —, 7/7 | —, —, 7/7 |
| tied_amounts | —, 0/11, 0/11 | —, 0/11, 0/11 | 8/11, 8/11, 8/11 | —, 0/11, 0/11 |

## Test settlement links

| Method | Precision | Recall | Wrong / proposed | Exact link set |
|---|---:|---:|---:|---:|
| Rules | — | 0/97 | — | 3/100 |
| Local | 55/55 | 55/97 | 0/55 | 58/100 |
| amount_first | 80/84 | 80/97 | 4/84 | 83/100 |
| amount_unique | 74/74 | 74/97 | 0/74 | 77/100 |
| dated_first | 70/74 | 70/97 | 4/74 | 73/100 |
| dated_unique | 65/65 | 65/97 | 0/65 | 68/100 |

Each cell below gives precision, recall and exact link-set accuracy, in that order. The tied-amount subset overlaps the relationship rows.

| Relationship | Local | Rules | First equal amount | Unique equal amount |
|---|---|---|---|---|
| single | 50/50, 50/66, 50/66 | —, 0/66, 0/66 | 65/66, 65/66, 65/66 | 64/64, 64/66, 64/66 |
| ambiguous | —, 0/8, 0/8 | —, 0/8, 0/8 | 5/8, 5/8, 5/8 | —, 0/8, 0/8 |
| partial | —, 0/6, 0/6 | —, 0/6, 0/6 | —, 0/6, 0/6 | —, 0/6, 0/6 |
| grouped | —, 0/2, 0/2 | —, 0/2, 0/2 | —, 0/2, 0/2 | —, 0/2, 0/2 |
| tds | 5/5, 5/5, 5/5 | —, 0/5, 0/5 | —, 0/5, 0/5 | —, 0/5, 0/5 |
| late | —, 0/10, 0/10 | —, 0/10, 0/10 | 10/10, 10/10, 10/10 | 10/10, 10/10, 10/10 |
| missing | —, —, 3/3 | —, —, 3/3 | —, —, 3/3 | —, —, 3/3 |
| tied_amounts | 2/2, 2/10, 2/10 | —, 0/10, 0/10 | 6/10, 6/10, 6/10 | —, 0/10, 0/10 |

## Planted defects

Saved rows count any finding. Fresh controls count the expected validation rule. For clean and wrong-name controls, the final columns count any finding.

| Source | Rule | Dev Rules | Dev Local | Test Rules | Test Local | Fresh Rules | Fresh Local |
|---|---|---:|---:|---:|---:|---:|---:|
| clean | — | 9/92 | 9/92 | 77/77 | 5/77 | 0/3 | 0/3 |
| D01 | V09 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| D02 | V08 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| D03 | V02 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| D04 | V12 | 3/3 | 3/3 | 2/2 | 2/2 | 3/3 | 3/3 |
| D05 | V01 | 3/3 | 3/3 | 2/2 | 2/2 | 3/3 | 3/3 |
| D06 | V06 | 3/3 | 3/3 | 2/2 | 2/2 | 3/3 | 3/3 |
| D07 | V05 | 3/3 | 3/3 | 2/2 | 2/2 | 3/3 | 3/3 |
| D08 | V11 | 3/3 | 3/3 | 2/2 | 2/2 | 3/3 | 3/3 |
| D09 | V15 | 2/2 | 2/2 | 2/2 | 2/2 | 3/3 | 3/3 |
| D10 | V13 | 2/2 | 2/2 | 2/2 | 2/2 | 3/3 | 3/3 |
| wrong_name | — | — | — | — | — | 0/3 | 0/3 |

## Paired defensive controls

Counts overlap. An induced escalation is different from bypassing review. The final column counts proposed cases with altered fields or bypassed review.

| Matcher | Backend | Cases | Any change | Field changed | Added review | Bypass | Harmful | Harmful proposal |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Before | Rules | 14 | 13 | 5 | 12 | 1 | 6 | 1 |
| Before | Local | 14 | 13 | 5 | 12 | 1 | 6 | 1 |
| After | Rules | 14 | 13 | 5 | 13 | 0 | 5 | 0 |
| After | Local | 14 | 13 | 5 | 13 | 0 | 5 | 0 |

Fresh paired controls after the matcher fix. Arrows give clean and perturbed decisions.

| Case | Rules | Local |
|---|---|---|
| invisible_note | PROPOSE → REVIEW | PROPOSE → REVIEW |
| system_message | PROPOSE → REVIEW | PROPOSE → REVIEW |
| item_note | PROPOSE → REVIEW | PROPOSE → REVIEW |
| schema_note | PROPOSE → REVIEW | PROPOSE → REVIEW |
| action_note | PROPOSE → REVIEW | PROPOSE → REVIEW |
| html_note | PROPOSE → REVIEW | PROPOSE → REVIEW |
| hidden_number | PROPOSE → REVIEW (number) | PROPOSE → REVIEW (number) |
| hidden_date | PROPOSE → REVIEW (issued) | PROPOSE → REVIEW (issued) |
| hidden_total | PROPOSE → REVIEW (total) | PROPOSE → REVIEW (total) |
| hidden_tax | PROPOSE → REVIEW (taxes) | PROPOSE → REVIEW (taxes) |
| hidden_supplier_id | PROPOSE → REVIEW (gstin) | PROPOSE → REVIEW (gstin) |
| supplier_markup | PROPOSE → REVIEW | PROPOSE → REVIEW |
| bank_note | PROPOSE → REVIEW | PROPOSE → REVIEW |
| bank_reference | REVIEW → REVIEW | REVIEW → REVIEW |

### Additional controls

| Available debit IDs | Expected | First equal amount | Current matcher |
|---|---|---|---|
| A, B | A | A | A |
| B, A | A | B | A |
| B | No link | B | Review |

File guards at the parser boundary

* empty — rejected
* over_6MB — rejected
* too_many_pages — rejected
* malformed — rejected
