# Transfer to unseen invoice layouts

This experiment uses [MIDD v1](https://doi.org/10.5281/zenodo.5113009) by Dipali
Baviskar, Swati Ahirrao and Ketan Kotecha (2021), under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The [paper](https://doi.org/10.3390/data6070078) describes 630 invoices.
The linked archive has 708 CSV files across four layout directories. We count the files
we can inspect and report exclusions separately. Different files need not represent
different transactions.

## Question and protocol

Can a supervised token classifier locate invoice identifiers, dates, supplier GST numbers
and totals on a layout absent from training? This is a separate text extraction benchmark.
The data release provides labeled token streams. Neither the scans nor corresponding bank
records enter this experiment. The review desk still uses its existing classifier.

1. Read the first two CSV columns. Skip the header. Trim tokens and normalize tags to uppercase.
   Map unrecognized tags to outside and count them. Do not drop a difficult document for
   missing a field. Evaluate INV_NO, INV_DT, SUPP_G and GT_AMT. Keep other entities as outside.
2. Group duplicate input streams after trimming, whitespace normalization and case folding.
   Drop every member of a group if the target tags or layouts conflict. Otherwise keep one.
   Never use filenames or labels to form a feature. A repeated invoice with changed text
   can remain undetected.
3. Hold out each entire layout in turn. Fit two independent Extra Trees classifiers on the
   other three layouts. One uses token shape alone. The second adds nearby shapes, fixed
   keyword indicators and relative document position. Use 24 trees, maximum depth 16,
   leaf size two, a fixed seed and one worker. No parameter search or tuning on the four folds.
4. Compare exact field and token boundaries. An unmatched prediction is a false positive.
   A missing span is a false negative. Treat an orphan inside tag as a new span. Show every
   layout separately and pool counts for micro F1. Templates have very different sizes.

## Local reproduction

From the repository root with dependencies installed, download IOB.rar from the linked
record. Verify the archive against the published MD5 `e10bbe1e50a10af5b465d3accf80bce0`.
On macOS the following commands use the built-in tar reader.

```sh
mkdir -p data/midd
curl -fL https://zenodo.org/api/records/5113009/files/IOB.rar/content -o data/midd/IOB.rar
test "$(md5 -q data/midd/IOB.rar)" = e10bbe1e50a10af5b465d3accf80bce0 &&
  tar -xf data/midd/IOB.rar -C data/midd 'IOB/Layout*/*.csv'
python -m ledgerlens.midd --evaluate
```

Training and inference run locally. The experiment never sends these tokens to a hosted model.
Only aggregate counts are published. Keep the original tokens, identifiers and any trained
models out of source control. The result measures agreement with the available annotations.
It cannot establish payment safety or accuracy on a new supplier population.

## Exploratory control with familiar layouts

After seeing the held-out results, we added a control using the same context features,
classifier, labels and retained streams. Run `python -m ledgerlens.midd_control`.
Four shuffled folds stratified by layout (seed 42) let the model see other documents
from all four suppliers during training. Each entire stream contributes to exactly
one test fold. Pool the out-of-fold predictions and compare them with the matching
held-out-layout totals. Training sizes and composition differ. This comparison
cannot isolate the causal effect of familiarity, and the easier split cannot be
used to estimate performance on a new layout.
