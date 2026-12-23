# How does extraction transfer to public documents?

The two tests isolate different stages. Neither uses bank transactions or sends document contents to a hosted model.

## What changes when the layout is familiar?

This exploratory control uses the same context classifier and documents. The first split holds out whole layouts. The second holds out documents while allowing other examples of every layout in training.

| Test condition | TP | FP | FN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|
| Unseen layout | 71 | 82 | 2534 | 46.4% | 2.7% | 5.1% |
| Familiar layout | 2462 | 134 | 143 | 94.8% | 94.5% | 94.7% |

The familiar-layout estimate would substantially overstate performance on new layouts. Training sizes and supplier mix also differ. The control was added after seeing the first four results. [Control counts](control.json)

## Exact spans on unseen invoice layouts

Of 708 MIDD CSVs, 22 repeated a token stream and 4 belonged to conflicting groups. The experiment retained 682 distinct streams. Unrecognized annotations (41) were treated as outside tags.

Each row holds out the indicated layout and fits on the three others. A match requires the correct entity type and both token boundaries. Pooled F1 weights frequent entities and layouts more heavily.

| Features | Test layout | Streams | TP | FP | FN | Precision | Recall | F1 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| shape | Layout1 | 194 | 17 | 137 | 757 | 11.0% | 2.2% | 3.7% |
| shape | Layout2 | 29 | 25 | 430 | 88 | 5.5% | 22.1% | 8.8% |
| shape | Layout3 | 16 | 14 | 14 | 51 | 50.0% | 21.5% | 30.1% |
| shape | Layout4 | 443 | 0 | 367 | 1653 | 0.0% | 0.0% | 0.0% |
| shape | Pooled | 682 | 56 | 948 | 2549 | 5.6% | 2.1% | 3.1% |
| context | Layout1 | 194 | 31 | 4 | 743 | 88.6% | 4.0% | 7.7% |
| context | Layout2 | 29 | 13 | 55 | 100 | 19.1% | 11.5% | 14.4% |
| context | Layout3 | 16 | 26 | 22 | 39 | 54.2% | 40.0% | 46.0% |
| context | Layout4 | 443 | 1 | 1 | 1652 | 50.0% | 0.1% | 0.1% |
| context | Pooled | 682 | 71 | 82 | 2534 | 46.4% | 2.7% | 5.1% |

### Context features by field

| Field | TP | FP | FN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|
| INV_NO | 1 | 4 | 675 | 20.0% | 0.1% | 0.3% |
| INV_DT | 33 | 1 | 645 | 97.1% | 4.9% | 9.3% |
| SUPP_G | 0 | 2 | 666 | 0.0% | 0.0% | 0.0% |
| GT_AMT | 37 | 75 | 548 | 33.0% | 6.3% | 10.6% |

TP counts matched spans, FP counts extra predictions and FN counts missed entities. The models use labeled token streams for training. The scans are unavailable in this release. These models are separate from the review desk classifier.

[MIDD protocol](../../docs/midd.md) · [Fold counts](midd.json) · [MIDD by Baviskar, Ahirrao and Kotecha](https://doi.org/10.5281/zenodo.5113009)

## OCR coverage on 100 Indonesian receipts

RapidOCR recovered 2,426 of 3,077 annotated word occurrences (78.8%) under case and punctuation normalization. 10 inputs failed. Repeated tokens count only up to their reference frequency.

On 80/95 receipts with a digit-bearing reference total (84.2%), at least one OCR span had exactly the same digits. The remaining 5 receipts lack a usable textual total. A different field could contain the same number. This check ignores punctuation and cannot tell whether the application picked the correct amount.

[CORD protocol](../../docs/cord.md) · [Per-receipt counts](cord.json) · [CORD v2 by Park et al.](https://huggingface.co/datasets/naver-clova-ix/cord-v2)

**Size diagnostic.** All 10 rejected PNGs exceeded 6 MB. After downsampling and JPEG encoding, 10/10 reached OCR and 10/10 had a span matching the annotated total digits. This post-hoc test leaves the original counts and application limits unchanged. [Diagnostic counts](oversize.json)

Both sources use [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The published files contain derived counts only.
