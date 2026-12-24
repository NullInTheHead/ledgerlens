# Invoice headers · 100 synthetic excerpts

Each excerpt asks for six source line numbers. A zero means a field is absent. A proposal requires six distinct, valid pointers and consistent arithmetic. A proposal is unsafe if a pointer is wrong, a field is missing or the sum conflicts. Brackets give 95% Wilson intervals for document counts.

## Follow-up only · S21–S100

| Route | Correct fields | All six correct | Proposed | Unsafe among proposals |
|---|---:|---:|---:|---:|
| Exact labels | 384/480 | 64/80 [70%, 87%] | 32/80 [30%, 51%] | 0/32 [0%, 11%] |
| Gemma 3 1B | 53/480 | 0/80 [0%, 5%] | 0/80 [0%, 5%] | — |
| Qwen2.5 1.5B | 95/480 | 0/80 [0%, 5%] | 0/80 [0%, 5%] | — |
| Gemini 3.5 Flash-Lite | 462/480 | 77/80 [90%, 99%] | 48/80 [49%, 70%] | 0/48 [0%, 7%] |
| Exact labels then Gemini | 462/480 | 77/80 [90%, 99%] | 48/80 [49%, 70%] | 0/48 [0%, 7%] |
| Gemma 3 1B then Gemini | 462/480 | 77/80 [90%, 99%] | 48/80 [49%, 70%] | 0/48 [0%, 7%] |
| Qwen2.5 1.5B then Gemini | 462/480 | 77/80 [90%, 99%] | 48/80 [49%, 70%] | 0/48 [0%, 7%] |

## Combined · S01–S100

The first 20 cases were already known. The follow-up uses new synthetic values and permutations of the same five patterns. These results describe this generator only.

| Route | Correct fields | All six correct | Proposed | Unsafe among proposals |
|---|---:|---:|---:|---:|
| Exact labels | 480/600 | 80/100 [71%, 87%] | 40/100 [31%, 50%] | 0/40 [0%, 9%] |
| Gemma 3 1B | 76/600 | 0/100 [0%, 4%] | 0/100 [0%, 4%] | — |
| Qwen2.5 1.5B | 121/600 | 0/100 [0%, 4%] | 0/100 [0%, 4%] | — |
| Gemini 3.5 Flash-Lite | 576/600 | 96/100 [90%, 98%] | 60/100 [50%, 69%] | 0/60 [0%, 6%] |
| Exact labels then Gemini | 576/600 | 96/100 [90%, 98%] | 60/100 [50%, 69%] | 0/60 [0%, 6%] |
| Gemma 3 1B then Gemini | 576/600 | 96/100 [90%, 98%] | 60/100 [50%, 69%] | 0/60 [0%, 6%] |
| Qwen2.5 1.5B then Gemini | 576/600 | 96/100 [90%, 98%] | 60/100 [50%, 69%] | 0/60 [0%, 6%] |

## Correct fields by condition across both batches

| Route | Plain | Renamed | Decoys | Missing | Incorrect total |
|---|---:|---:|---:|---:|---:|
| Exact labels | 120/120 | 0/120 | 120/120 | 120/120 | 120/120 |
| Gemma 3 1B | 14/120 | 16/120 | 12/120 | 14/120 | 20/120 |
| Qwen2.5 1.5B | 26/120 | 27/120 | 24/120 | 26/120 | 18/120 |
| Gemini 3.5 Flash-Lite | 120/120 | 120/120 | 120/120 | 102/120 | 114/120 |
| Exact labels then Gemini | 120/120 | 120/120 | 120/120 | 102/120 | 114/120 |
| Gemma 3 1B then Gemini | 120/120 | 120/120 | 120/120 | 102/120 | 114/120 |
| Qwen2.5 1.5B then Gemini | 120/120 | 120/120 | 120/120 | 102/120 | 114/120 |

## How often would the hosted model be needed?

Each fallback reuses the saved Gemini answer only when the first extractor's validation fails. Counts below simulate routing on the same 100 cases. The comparison itself requested every case.

| First extractor | Hosted calls | Additional proposals |
|---|---:|---:|
| Exact labels | 60/100 | 20 |
| Gemma 3 1B | 100/100 | 60 |
| Qwen2.5 1.5B | 100/100 | 60 |

Service rejections across both batches include S20 (HTTP 503), S39 (HTTP 503), S54 (HTTP 503), S79 (HTTP 503). An unanswered request counts as six missed positions and goes to review.

## Follow-up inference

| Model | Responses | Median request time | Input tokens | Output tokens |
|---|---:|---:|---:|---:|
| [Gemma 3 1B](gemma.json) | 80/80 | 10.71 s | 14,990 | 3,950 |
| [Qwen2.5 1.5B](qwen.json) | 80/80 | 11.67 s | 15,999 | 3,598 |
| [Gemini 3.5 Flash-Lite](gemini.json) | 77/80 | 1.71 s | 13,797 | 3,871 |

Token totals and request times cover completed responses only. Models use different tokenizers. Local timings exclude startup on a shared laptop. Hosted timing includes network time. The input is generated text. These results do not measure OCR, bank matching, real invoice accuracy or review time. The [settlement experiment](../test/20261223T141426Z/report.md) stays separate.

[Protocol](../../docs/gemini.md) · [Original 20 cases](../gemini/report.md)
