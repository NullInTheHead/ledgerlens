# What can a valid-looking invoice hide?

A finding identifies a specific discrepancy in the simulation. A blank findings
list still leaves important questions open. Consider a supplier with a plausible
name and a copied identifier. Every sum can agree, every quoted value can match
the image and the document can still name the wrong supplier.

[Validator](../ledgerlens/decide.py) · [Simulation settings](../ledgerlens/policy.json) · [Tests](../tests/test_pipeline.py) · [Diagnostic experiment](../reports/diagnostics/report.md)

| Rule | What triggers a finding | Example the rule can miss |
|---|---|---|
| V01 | Required field or item list missing | A complete two-page invoice lost a line on page two, but one line remains. |
| V02 | Supplier identifier has the wrong format | A fabricated identifier can have the right sequence of letters and digits. |
| V03 | Check character mismatch | An identifier copied intact from another supplier still checks out. |
| V04 | Supplier prefix outside the simulated states | The wrong branch may be in another supported state. |
| V05 | Tax split conflicts with the stated place | A wrong place and a split calculated from that place agree with each other. |
| V06 | Quantity times price less discount differs from the taxable line | A supplier doubles both quantity and taxable amount on a line with no discount. |
| V07 | Taxable items disagree with subtotal | Two line errors of equal size and opposite signs cancel. |
| V08 | Rate outside the configured list or tax sum mismatch | A listed rate applied to the wrong item can still produce a consistent sum. |
| V09 | Subtotal, tax and rounding disagree with total | An extra line is counted in every downstream amount. |
| V10 | Absolute rounding reaches one rupee | A fabricated adjustment of 90 paise stays under the limit. |
| V11 | Issue date missing or outside the reporting window | A day and month reversal can leave the date inside the window. |
| V12 | Suspicious match to a prior invoice for the same identifier | An earlier duplicate may be absent from the supplied history. |
| V13 | Supplier and buyer identifiers equal | Two different, valid-looking identifiers can be swapped. |
| V14 | Product code has an unexpected length or a non-digit | A six-digit code can describe the wrong product. |
| V15 | Present amount wording disagrees with whole rupees | A change confined to paise leaves the whole-rupee words unchanged. |
| V16 | A selected critical field lacks a matching quote in the extracted spans | An OCR digit error shared by the quote and parsed value can survive. |
| V17 | Nonpositive total, quantity, price or taxable item value | A unit price ten times too large is still positive. |

## Where the rounding boundary falls

The simulation stores money as integer paise. V06 through V09 flag absolute
differences **above 100 paise**. A discrepancy of exactly 100 passes those
comparisons and 101 fails. V10 separately warns at 100 paise of rounding.
Calculating tax on each rounded line before summing can differ from rounding
once on the full subtotal. The tolerance allows small discrepancies from either
method. It also lets some genuine errors through.

## What to inspect

Compare a critical value with the original rendering. A matching quote checks
the extraction against the available text. Confirm supplier identity from an
independent record and inspect the underlying debit before any real decision.
The [controlled experiment](diagnostics.md) found all three plausible supplier
substitutions passed the deterministic checks on both offline readers.
