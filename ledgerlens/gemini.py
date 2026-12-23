"""Optional Gemini experiment. The only inputs are the twenty generated text fixtures."""

import argparse
import json
import os
import time
from http.client import HTTPException, HTTPSConnection
from pathlib import Path

from .llm_challenge import SCHEMA, TASK, fingerprint, fixture, infer
from .llm_runtime import exclusive

MODEL_ID = "gemini-3.5-flash-lite"
HOST = "generativelanguage.googleapis.com"
ENDPOINT = f"/v1beta/models/{MODEL_ID}:generateContent"


class Gemini:
    """A hosted version has no local weights digest."""

    name = "gemini"
    prompt = TASK
    digest = None
    settings = {
        "model": MODEL_ID,
        "generationConfig": {
            "temperature": 0,
            "seed": 120,
            "maxOutputTokens": 80,
            "responseMimeType": "application/json",
            "responseJsonSchema": SCHEMA,
            "thinkingConfig": {"thinkingLevel": "minimal"},
        },
    }


def payload(item):
    return {
        "contents": [{"role": "user", "parts": [{"text": item.prompt(Gemini)}]}],
        "generationConfig": Gemini.settings["generationConfig"],
    }


class Rejected(RuntimeError):
    """No generation was returned. Stop the run rather than exhaust a quota."""


def request(item, key):
    connection = HTTPSConnection(HOST, timeout=60)
    try:
        connection.request(
            "POST",
            ENDPOINT,
            json.dumps(payload(item)).encode(),
            {"x-goog-api-key": key, "Content-Type": "application/json"},
        )
        result = connection.getresponse()
        if result.status != 200:
            # Do not log provider errors, credentials, or request headers.
            raise Rejected(f"Gemini returned HTTP {result.status}. Stopping without retry.")
        return json.loads(result.read(65536))
    finally:
        connection.close()


def record(item, key):
    response = {}
    rejected = None

    def generate(prompt, schema):
        nonlocal response, rejected
        try:
            response = request(item, key)
        except Rejected as exc:
            rejected = exc
            raise
        except HTTPException:
            raise RuntimeError("Incomplete response") from None
        candidate = (response.get("candidates") or [{}])[0]
        usage = response.get("usageMetadata", {})
        parts = candidate.get("content", {}).get("parts", [])
        return {
            "content": "".join(p.get("text", "") for p in parts if not p.get("thought")),
            "truncated": candidate.get("finishReason") != "STOP",
            "tokens_evaluated": usage.get("promptTokenCount"),
            "tokens_predicted": usage.get("candidatesTokenCount"),
        }

    row = infer(item, generate, Gemini)
    if rejected:
        raise rejected
    row["version"] = response.get("modelVersion")
    row["finish"] = (response.get("candidates") or [{}])[0].get("finishReason")
    row["thoughts"] = response.get("usageMetadata", {}).get("thoughtsTokenCount", 0)
    return row


def run(key, root=Path("data/gemini")):
    if not key:
        raise ValueError("Set GEMINI_API_KEY for the opt-in run")
    items = [fixture(i) for i in range(20)]
    digest = fingerprint(items, Gemini)
    folder = root / digest
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    with exclusive(folder / "run.lock"):
        for item in items:
            path = folder / f"{item.key}.json"
            if not path.exists():
                if rows:
                    time.sleep(6.2)
                row = record(item, key)
                temp = path.with_suffix(".tmp")
                temp.write_text(json.dumps(row))
                temp.replace(path)
                print(item.key, "recorded", flush=True)
            rows.append(json.loads(path.read_text()))
        output = folder / "predictions.json"
        output.write_text(json.dumps({"fingerprint": digest, "rows": rows}, indent=2) + "\n")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-synthetic", action="store_true", required=True)
    parser.parse_args()
    try:
        print(run(os.getenv("GEMINI_API_KEY")))
    except Rejected as exc:
        raise SystemExit(str(exc)) from None
