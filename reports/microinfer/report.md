# MicroInfer on 20 additional development invoices

**20/20** native Qwen readings recovered both fields with unique source evidence.
Exact-label rules passed the same check on **20/20**.
The policy required review for **20/20** native readings because
the experiment omits supplier and financial fields.

Both readers saw the same first three colon-bearing lines of each synthetic PDF.
We checked each pair against all labelled source spans before comparing it to
the generated label. The pair is withheld if either value fails.

| Check | Count |
|---|---:|
| Pairs with unique source evidence | 20/20 |
| Correct invoice numbers after withholding | 20/20 |
| Correct issue dates after withholding | 20/20 |
| Multi-page PDFs | 0/20 |
| Withheld on multi-page PDFs | 0 |
| Attempts with a JSON fence | 20/20 |

No pair failed the evidence check. The earlier [two-page case](headers.json) shows one limit.
A repeated label can fail the unique-source requirement even if both
appearances contain the same text.

The 20 native attempts took 126.497 seconds in aggregate.
Median attempt time was 5.569 seconds, including startup,
response parsing and evidence checks. Each process loaded the INT8 model afresh.
This measures one laptop under its current load. It does not isolate decoder speed.

The native reader gave no additional correct pairs on this sample. The exact-label reader works without loading a language model.

These are the next 20 development text PDFs after the three used to refine the
integration. They share synthetic layouts and exclude scans. The results cannot
establish performance on unfamiliar invoices or full-document settlement.

Run `python -m ledgerlens.native_report --check` to regenerate the comparison
from the development manifest and saved readings.

[Protocol and early failures](../../docs/microinfer.md) · [Saved attempts](additional.json)
