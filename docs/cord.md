# OCR coverage on CORD v2

Use the 100 test images from [CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2)
by Park et al., [CC BY 4.0](https://github.com/clovaai/cord). These are Indonesian receipts.
They test the existing RapidOCR path on real images outside the synthetic invoice generator.
The extractor receives only the image bytes, with the same size restrictions as the review desk.

Two checks are fixed before inference.

* Split case-folded text into alphanumeric tokens and count the multiset intersection of recognized
  tokens and words annotated in valid lines. Divide by the annotated token count. Reordering is
  ignored and extra predictions are unpenalized. A matching word can occur elsewhere on the page.
* For receipts with a textual total price containing digits, ask whether any single OCR span contains
  exactly that sequence of digits after removing all other characters. The match ignores punctuation
  and may come from cash or another amount with the same digits. It measures evidence availability.
  It does not establish correct field selection, currency or decimal placement.

Include input failures as zero matches. Only counts and error classes are published. Computation
stays local. No receipt or derived text goes to a model API. This evaluation says nothing about
GST validation or bank matching.

## Reproduce

Use a clean working directory for each independent run. The script can resume from completed
rows in `data/cord/records/`. Install PyArrow separately for this experiment and download
the pinned test Parquet. The script checks its SHA-256 before reading images.

```sh
python -m pip install pyarrow==27.0.0
mkdir -p data/cord
curl -fL https://huggingface.co/datasets/naver-clova-ix/cord-v2/resolve/7f0115a4b758a71d6473b8d085751692da2fef98/data/test-00000-of-00001-9c204eb3f4e11791.parquet -o data/cord/test.parquet
python -m ledgerlens.cord --evaluate
```
