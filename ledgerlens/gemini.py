"""Optional Gemini experiment. The only inputs are generated text fixtures."""

import argparse
import json
import os
import time
from http.client import HTTPException, HTTPSConnection
from pathlib import Path

from .llm_challenge import SCHEMA, TASK, challenge, fingerprint, infer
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
    """Stop on quota or client errors. Keep service failures as distinct outcomes."""

    def __init__(self, message, status=None):
        self.status = status
        super().__init__(message)


def request(item, key):
    return send(payload(item), key)


def send(body, key):
    connection = HTTPSConnection(HOST, timeout=60)
    try:
        connection.request(
            "POST",
            ENDPOINT,
            json.dumps(body).encode(),
            {"x-goog-api-key": key, "Content-Type": "application/json"},
        )
        result = connection.getresponse()
        if result.status != 200:
            # Do not log provider errors, credentials, or request headers.
            raise Rejected(f"Gemini returned HTTP {result.status}. No retry.", result.status)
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


def run(key, root=Path("data/gemini"), *, extension=False):
    if not key:
        raise ValueError("Set GEMINI_API_KEY for the opt-in run")
    items = challenge(extension)
    digest = fingerprint(items, Gemini)
    folder = root / digest
    folder.mkdir(parents=True, exist_ok=True)
    rows, rejections = [], []
    with exclusive(folder / "run.lock"):
        failures = 0
        for index, item in enumerate(items):
            path = folder / f"{item.key}.json"
            fresh = not path.exists()
            if fresh:
                if rows or rejections:
                    time.sleep(6.2)
                try:
                    row = record(item, key)
                except Rejected as exc:
                    if not extension or not exc.status or not 500 <= exc.status < 600:
                        raise
                    row = {"id": item.key, "status": exc.status}
                temp = path.with_suffix(".tmp")
                temp.write_text(json.dumps(row))
                temp.replace(path)
                print(item.key, "recorded", flush=True)
            row = json.loads(path.read_text())
            if row["id"] != item.key:
                raise ValueError("Case ID differs from its checkpoint")
            if "status" in row:
                rejections.append(row)
                failures += 1
                if fresh and failures >= 3 and index + 1 < len(items):
                    raise Rejected("Three consecutive service failures. Pause the run.")
            else:
                failures = 0
                rows.append(row)
        output = folder / "predictions.json"
        saved = {"fingerprint": digest, "rows": rows}
        if extension:
            saved["rejections"] = rejections
        output.write_text(json.dumps(saved, indent=2) + "\n")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-synthetic", action="store_true", required=True)
    parser.add_argument("--extension", action="store_true", help="Run S21–S100 only")
    args = parser.parse_args()
    try:
        print(run(os.getenv("GEMINI_API_KEY"), extension=args.extension))
    except Rejected as exc:
        raise SystemExit(str(exc)) from None
