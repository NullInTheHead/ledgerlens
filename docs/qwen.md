# Exploratory second model

After examining the Gemma 3 1B result, I selected Qwen2.5-1.5B-Instruct Q4_K_M for a follow-up on the **same** 20 excerpts. This is exploratory. These cases cannot serve as a fresh test of a model selected after seeing Gemma's errors. No extra examples, retries for answer quality, prompt tuning, thresholds or parameter search are part of this follow-up.

The user instruction, synthetic text, order, output grammar, 512-token context, 80-token generation cap, zero temperature, seed, source-pointer checks and fallback rule are unchanged. The [official Qwen chat template](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct/blob/main/tokenizer_config.json) supplies its default system message, role boundaries and end-of-message token. A test checks byte equality of the two user messages for every example. The [same scoring definitions](llm-protocol.md) apply.

## Local setup

The [official model file](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/blob/91cad51170dc346986eccefdc2dd33a9da36ead9/qwen2.5-1.5b-instruct-q4_k_m.gguf) is 1,117,320,736 bytes. No account is needed. The following optional command downloads only the pinned weights into the ignored data directory. The runner checks SHA-256 against the publisher's digest before loading the model.

```sh
mkdir -p data/models
curl -q -fL --max-filesize 1117320736 \
  https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/91cad51170dc346986eccefdc2dd33a9da36ead9/qwen2.5-1.5b-instruct-q4_k_m.gguf \
  -o data/models/qwen2.5-1.5b-instruct-q4_k_m.gguf
python -m ledgerlens.llm_challenge --run-local --model qwen
```

The runtime uses the same single CPU thread and temporary localhost server as Gemma. Pass `--server /path/to/llama-server` if the executable is elsewhere. Cache files and checkpoints live under `data/qwen/<fingerprint>/`. The original Gemma answers and report are independent of this directory.

## Replay

The [follow-up implementation](https://github.com/NullInTheHead/ledgerlens/tree/d0169f4) was committed before starting Qwen inference. See [the original report](../reports/llm/report.md) for the earlier experiment. Both runs used an Apple M3 laptop and the llama.cpp binary packaged with Ollama 0.33.3. Simultaneous work on the laptop makes latency comparisons approximate.

```sh
python -m ledgerlens.llm_comparison --predictions data/qwen/*/predictions.json
```

The scorer verifies each model's own configuration fingerprint, checks that cases align, then recomputes all positions from the saved answers. A failed call stays in the denominator. A failure receives no credit for any field and always goes to review. Missing means that the field is absent from the source and zero is the correct pointer. A field-level success requires its exact reference position. A correct proposal requires all six positions and no planted source defect.

Each invoice contributes six correlated fields. The report uses raw counts for fields and Wilson intervals at document level. The model-specific fallback replays the answer it would have requested only if rules failed. It cannot recover a proposal that passed the rules with a wrong field. Neither experimental model is connected to the review desk.

## Findings

[The paired report](../reports/qwen/report.md) shows a three-position difference between Qwen (26/120) and Gemma (23/120). Neither produced one completely correct six-field extraction or a proposal. This small difference cannot establish a general model preference. The exact-label baseline remained the strongest on this challenge at 96/120, although it missed all 24 renamed fields.

All 20 Qwen requests returned. Three failed initial output validation. Eleven more reused a line for multiple fields, and the remaining six failed checks on field content. A fallback policy using Qwen lost correct positions on missing-field and bad-sum cases, since a failed consistency check triggered replacement of an otherwise accurate extraction. It added no proposed acceptances. The original [Gemma answers](../reports/llm/predictions.json) are unchanged.

Run `python -m ledgerlens.llm_comparison --check` to rebuild the comparison from the two published sets of responses without downloading weights or starting a model.
