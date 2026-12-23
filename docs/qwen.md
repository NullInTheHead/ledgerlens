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
