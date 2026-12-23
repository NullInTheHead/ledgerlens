# Can a local model recover renamed invoice fields?

Twenty new synthetic text excerpts, six source positions each. Rows below use the same excerpts. Brackets give 95% Wilson intervals for document counts, conditional on the experiment design. With only four examples per condition these results are descriptive.

| Route | Correct fields | All six correct | Proposed | Unsafe among proposals |
|---|---:|---:|---:|---:|
| Exact labels | 96/120 | 16/20 [58%, 92%] | 8/20 [22%, 61%] | 0/8 [0%, 32%] |
| Gemma 3 1B | 23/120 | 0/20 [0%, 16%] | 0/20 [0%, 16%] | — |
| Rules then Gemma | 65/120 | 8/20 [22%, 61%] | 8/20 [22%, 61%] | 0/8 [0%, 32%] |

An exact extraction can still need review. For example, an invoice may print a total that contradicts its subtotal and tax. Conversely a pointer to a buyer identifier can pass format validation while referring to the wrong party.

## Documents with six correct positions

| Condition | Exact labels | Gemma 3 1B | Rules then Gemma |
|---|---:|---:|---:|
| plain | 4/4 | 0/4 | 4/4 |
| aliases | 0/4 | 0/4 | 0/4 |
| decoys | 4/4 | 0/4 | 4/4 |
| missing | 4/4 | 0/4 | 0/4 |
| bad_sum | 4/4 | 0/4 | 0/4 |

## What failed

Wrong model pointers by field, including omissions and invalid responses.

| Field | Missing or incorrect |
|---|---:|
| number | 18/20 |
| issued | 15/20 |
| supplier | 18/20 |
| subtotal | 16/20 |
| tax | 17/20 |
| total | 13/20 |

The runtime reported 0 failed calls. Of 20 responses, 1 failed the output contract and 19 reused a source line across fields. Both conditions trigger review.

## Cost and scope

One CPU thread, 512-token context, 80-token output cap. The median request took 10.58 s. Total request time was 235.02 s. These timings exclude model loading and waits for the shared resource lock.

Fallback would request the model on 12/20 excerpts. The comparison ran all 20 locally to score the model-only baseline. No paid API was used.

See [the protocol](../../docs/llm-protocol.md) and [raw answers](predictions.json). This is a line-selection experiment. The published PDF, OCR and settlement benchmark is separate.
