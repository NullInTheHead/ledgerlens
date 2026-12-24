"""Shared decoder deadline, preprocessing and provenance for the local desk."""

import json
import os
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

from .extract import Document, extract
from .models import CONFIG
from .synthetic import digest
from .tracing import Recorder

ROOT = Path(__file__).resolve().parent


class Rejection(ValueError):
    """A fixed reason code suitable for logs."""


def parse(folder: Path, timeout: float) -> Document:
    """Keep native PDF and image decoding in a child with a wall-clock deadline."""
    env = {
        key: os.environ[key]
        for key in ("HOME", "PATH", "TMPDIR", "LANG", "SYSTEMROOT")
        if key in os.environ
    }
    env.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", VECLIB_MAXIMUM_THREADS="1")
    try:
        subprocess.run(
            [sys.executable, "-m", "ledgerlens.intake_page", str(folder.resolve())],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            cwd=ROOT.parent,
            env=env,
            timeout=timeout,
            check=True,
        )
    except subprocess.TimeoutExpired:
        raise Rejection("decode_timeout") from None
    except subprocess.CalledProcessError:
        raise Rejection("invalid_or_unreadable_document") from None
    return Document.model_validate_json((folder / "document.json").read_text())


def provenance(timeout):
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            timeout=3,
            check=True,
            capture_output=True,
            text=True,
        )
        revision = result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        revision = None
    modules = (
        "ingestion",
        "tracing",
        "intake",
        "intake_page",
        "bank_csv",
        "extract",
        "decide",
        "pipeline",
        "web",
        "models",
    )
    vocabulary = sorted(Path("data/dev").glob("*.json"))
    info = {
        "vocabulary_sha": digest("".join(digest(p.read_bytes()) for p in vocabulary).encode()),
        "timeout_seconds": timeout,
        "method": "Quality gate",
        "classifier": "character TF-IDF, cosine 1-nearest neighbour",
        "prompt_sha": None,
        "model_calls": 0,
        "policy": CONFIG,
        "decoder": "RapidOCR ONNX or PDF text layer",
        "versions": {name: version(name) for name in ("rapidocr", "pymupdf", "scikit-learn")},
        "sources": {name: digest((ROOT / f"{name}.py").read_bytes()) for name in modules},
    }
    return revision, digest(json.dumps(CONFIG, sort_keys=True).encode()), json.dumps(info)


def prepared_case(doc, path, read_time, *, started_at):
    trace = Recorder(started_at, read_time)
    case = {"doc": doc, "path": str(path), "read_time": read_time}
    case["trace"] = trace
    for backend in ("local", "rules"):
        start = perf_counter()
        result = extract(doc, backend)
        end = perf_counter()
        trace.record(backend + ".extract", start, end)
        case[backend] = {"result": result, "seconds": end - start}
    return case


def desk_run(origin, bank, timeout=None):
    revision, config_sha, metadata = provenance(timeout)
    payments = [payment.model_dump(mode="json") for payment in bank]
    return {
        "origin": origin,
        "git": revision,
        "config_sha": config_sha,
        "bank_sha": digest(json.dumps(payments, sort_keys=True).encode()),
        **json.loads(metadata),
    }
