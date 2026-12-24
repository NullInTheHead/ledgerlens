# Optional MicroInfer shadow reader

This local integration runs a separate [MicroInfer](https://github.com/NullInTheHead/microinfer) checkout. It uses Qwen2.5-0.5B-Instruct INT8 in the C++ engine. The GPT-2 demo is unsuitable for this task. The local desk, Compose image and benchmark replays do not start the engine.

## First development run

On 24 December 2026, the first integration used the [native Qwen decoder](https://github.com/NullInTheHead/microinfer/commit/7343d9a9147813ba3c72577a366ed072d969c6e2) on three synthetic development PDFs (000, 001, 002). Each one received its own process and one CPU thread. The prompt included all lines containing a colon. The parse contract required a bare JSON object with an invoice number and ISO date. Both values needed unique matching evidence.

The [first run](../reports/microinfer/first.json) used four launches. The first two replies failed the schema check. The third request reached its 20-second deadline, then its one allowed retry also failed the schema check. **No pair passed.** The recorded statuses concern the entire answer. Raw replies are discarded, so the log cannot establish whether individual strings were correct. All three invoices went to review. The small run under concurrent workload is a development observation only.

## Run locally

Use trusted sibling checkouts on macOS or Linux. Prepare the MicroInfer Python environment and dependencies as described in that project. Its fetch script downloads public weights and verifies their digests.

```sh
cd ../microinfer
tools/fetch_qwen.sh
python tools/qwen_export.py --bits 8
cmake -S . -B build -DBUILD_TEXT=ON -DCMAKE_BUILD_TYPE=Release
cmake --build build --target qwen_stream -j2
cd ../ledgerlens
. .venv/bin/activate
python -m ledgerlens.synthetic
python -m ledgerlens.microinfer --run --engine ../microinfer
```

The command opens the verified development manifest. No uploads, audit records, hosted API calls or frozen evaluation inputs enter the request. It launches a trusted local binary with an allowlisted environment. Treat the binary and model files as executable dependencies. Process bounds do not sandbox them.

The reader returns the same `Extraction` object as the rules and classifier readers. It feeds the existing validator, bank matcher and policy. Missing financial fields require review even when both header fields succeed. The output contains statuses, timing and correctness flags. It cannot approve a payment or modify the SQLite desk.

Each run allows four attempts across three cases, including at most one retry per case. Only a timeout or temporary process unavailability (exit 75) can retry, after a short delay. Broken streams, truncation, invalid JSON, unsupported values and ambiguous source spans stop immediately. The command locks out another native demo from the same checkout and kills an unfinished child on failure. The output limit is 40 tokens and 16 KiB of framed bytes. The 90-second shared deadline limits further inference, excluding Python startup and teardown. Exit 1 means incomplete extraction. Exit 2 means a setup failure.

Run `python -m pytest tests/test_microinfer.py` without weights. Tests exercise real pipes with a tiny fake child, partial UTF-8 pieces, oversized and malformed responses, timeouts, budget exhaustion, refusal and value grounding.
