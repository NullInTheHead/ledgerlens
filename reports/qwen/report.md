# Two small instruction models on identical invoice excerpts

This follow-up reused 20 synthetic cases after the first result was known. The comparison is exploratory. The original Gemma run and all rules are fixed. Each model used its native chat wrapper around the same user request.

## Extraction and review

| Route | Correct fields | All six correct | Proposed | Unsafe among proposals |
|---|---:|---:|---:|---:|
| Exact labels | 96/120 | 16/20 [58%, 92%] | 8/20 [22%, 61%] | 0/8 [0%, 32%] |
| Gemma 3 1B | 23/120 | 0/20 [0%, 16%] | 0/20 [0%, 16%] | — |
| Qwen2.5 1.5B | 26/120 | 0/20 [0%, 16%] | 0/20 [0%, 16%] | — |
| Rules then Gemma | 65/120 | 8/20 [22%, 61%] | 8/20 [22%, 61%] | 0/8 [0%, 32%] |
| Rules then Qwen | 64/120 | 8/20 [22%, 61%] | 8/20 [22%, 61%] | 0/8 [0%, 32%] |

Brackets give 95% Wilson intervals for document counts. A dash means the rate is undefined. A printed error can be extracted correctly and still need review. A fallback route keeps rules-based proposals and uses the recorded model output only for cases that failed the rules.

## Correct fields by condition

| Condition | Exact labels | Gemma | Qwen | Gemma fallback | Qwen fallback |
|---|---:|---:|---:|---:|---:|
| plain | 24/24 | 5/24 | 6/24 | 24/24 | 24/24 |
| aliases | 0/24 | 7/24 | 8/24 | 7/24 | 8/24 |
| decoys | 24/24 | 1/24 | 4/24 | 24/24 | 24/24 |
| missing | 24/24 | 4/24 | 4/24 | 4/24 | 4/24 |
| bad_sum | 24/24 | 6/24 | 4/24 | 6/24 | 4/24 |

## Evidence checks and latency

| Model | Failed calls | Invalid responses | Reused lines | Median request |
|---|---:|---:|---:|---:|
| Gemma 3 1B | 0 | 1 | 19 | 10.58 s |
| Qwen2.5 1.5B | 0 | 3 | 11 | 16.29 s |

The invalid count includes failed calls and pointers outside the source. The reused-line count only includes responses that pass that initial parsing step. Other responses can fail a date, identifier or arithmetic check.

Request time excludes loading and resource waits. Both runs shared a laptop with other jobs. The same single CPU thread limit applied to both models. No private invoices or cloud API were used.

[Protocol and weights](../../docs/qwen.md) · [Original run](../llm/report.md) · [Gemma answers](../llm/predictions.json) · [Qwen answers](predictions.json)
