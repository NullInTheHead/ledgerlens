# Can a hosted model recover renamed invoice fields?

These exploratory results reuse the 20 synthetic excerpts from the local experiments. Each field must point to the right input line, or to zero for a missing field. The validation rules remain unchanged.

Gemini returned 19/20 answers. It identified 114/114 fields on answered requests. Service failures included S20 (HTTP 503). Each unanswered request counts as six misses and requires review.

| Route | Correct fields | All six correct | Proposed | Unsafe among proposals |
|---|---:|---:|---:|---:|
| Exact labels | 96/120 | 16/20 [58%, 92%] | 8/20 [22%, 61%] | 0/8 [0%, 32%] |
| Gemma 3 1B | 23/120 | 0/20 [0%, 16%] | 0/20 [0%, 16%] | — |
| Qwen2.5 1.5B | 26/120 | 0/20 [0%, 16%] | 0/20 [0%, 16%] | — |
| Gemini 3.5 Flash-Lite | 114/120 | 19/20 [76%, 99%] | 12/20 [39%, 78%] | 0/12 [0%, 24%] |
| Rules then Gemini | 114/120 | 19/20 [76%, 99%] | 12/20 [39%, 78%] | 0/12 [0%, 24%] |

Brackets show 95% Wilson intervals. The fallback keeps validated exact-label proposals and uses Gemini only for the other cases. A correct pointer can still refer to a contradictory total. The validator must check the amounts separately.

## Correct field positions by condition

| Condition | Exact labels | Gemma | Qwen | Gemini | Gemini fallback |
|---|---:|---:|---:|---:|---:|
| plain | 24/24 | 5/24 | 6/24 | 24/24 | 24/24 |
| aliases | 0/24 | 7/24 | 8/24 | 24/24 | 24/24 |
| decoys | 24/24 | 1/24 | 4/24 | 24/24 | 24/24 |
| missing | 24/24 | 4/24 | 4/24 | 24/24 | 24/24 |
| bad_sum | 24/24 | 6/24 | 4/24 | 18/24 | 18/24 |

## Limits

The median completed request took 1.68 s including network time. Tokenizers, decoding engines and hardware differed. Each condition has four cases. The prompts used generated text only, with no OCR or bank matching. These results cannot predict savings or safety on real invoices. The hosted route stays out of the review desk.

[Protocol](../../docs/gemini.md) · [Recorded first attempts](first-pass.json) · [Local results](../qwen/report.md)
