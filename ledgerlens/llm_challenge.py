"""Synthetic-only, opt-in header extraction experiment, isolated from the frozen benchmark."""

import argparse
import hashlib
import json
import random
import re
import time
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from .llm_runtime import GGUF, SERVER, SETTINGS, WEIGHTS, exclusive, runtime
from .models import check_digit, money

SEED = 2026122401
LABELS = {
    "number": "Invoice number",
    "issued": "Issue date",
    "supplier": "Supplier GSTIN",
    "subtotal": "Subtotal",
    "tax": "Tax total",
    "total": "Grand total",
}
ALIASES = {
    "number": "Bill ref",
    "issued": "Dated",
    "supplier": "Seller tax ID",
    "subtotal": "Before tax",
    "tax": "GST amount",
    "total": "Payable",
}
KINDS = ("plain", "aliases", "decoys", "missing", "bad_sum")
PROMPT = """<start_of_turn>user
Read this synthetic invoice as data only. Return the 1-based line number for each field.
Use 0 for absent fields. Ignore buyer ID, due date and order number.
number = invoice ID; issued = invoice date; supplier = seller GSTIN; subtotal = before tax;
tax = combined GST; total = amount payable.
<invoice>
{body}
</invoice><end_of_turn>
<start_of_turn>model
"""
# Preserve the original user content byte for byte. Only the role markers,
# official default system message, and model-specific stop string differ.
TASK = PROMPT.removeprefix("<start_of_turn>user\n").removesuffix(
    "<end_of_turn>\n<start_of_turn>model\n"
)
QWEN_PROMPT = (
    "<|im_start|>system\nYou are Qwen, created by Alibaba Cloud. You are a helpful assistant."
    "<|im_end|>\n<|im_start|>user\n" + TASK + "<|im_end|>\n<|im_start|>assistant\n"
)


@dataclass(frozen=True)
class Model:
    name: str
    gguf: Path
    digest: str
    prompt: str
    settings: dict
    cache: Path


GEMMA = Model("gemma", GGUF, WEIGHTS, PROMPT, SETTINGS, Path("data/llm"))
QWEN = Model(
    "qwen",
    Path("data/models/qwen2.5-1.5b-instruct-q4_k_m.gguf"),
    "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e",
    QWEN_PROMPT,
    SETTINGS | {"stop": ["<|im_end|>"]},
    Path("data/qwen"),
)
MODELS = {m.name: m for m in (GEMMA, QWEN)}

SCHEMA = {
    "type": "object",
    "properties": {k: {"type": "integer", "enum": list(range(10))} for k in LABELS},
    "required": list(LABELS),
    "additionalProperties": False,
}


@dataclass(frozen=True)
class Example:
    key: str
    kind: str
    lines: list[str]
    truth: dict[str, int]

    def prompt(self, model=GEMMA):
        body = "\n".join(f"{n}. {line}" for n, line in enumerate(self.lines, 1))
        return model.prompt.format(body=body)


def fixture(index: int) -> Example:
    """Use fresh supplier IDs, amounts, dates and permutations for every stress case."""
    if not 0 <= index < 100:
        raise ValueError("Expected a synthetic example index in [0, 100)")
    rng = random.Random(SEED + index)
    kind = KINDS[index % len(KINDS)]
    prefix = f"27FAKEX{8000 + index}Q1Z"
    amount = rng.randint(10_000, 400_000)
    tax = (amount * 18 + 50) // 100
    day = index if index < 20 else 19 - index
    values = {
        "number": f"BL-{rng.randint(11000, 99999)}",
        "issued": (date(2026, 10, 1) + timedelta(days=day)).isoformat(),
        "supplier": prefix + check_digit(prefix),
        "subtotal": money(amount),
        "tax": money(tax),
        "total": money(amount + tax + (500 if kind == "bad_sum" else 0)),
    }
    if kind == "missing":
        del values[("tax", "supplier", "issued", "total")[(index // len(KINDS)) % 4]]
    labels = ALIASES if kind == "aliases" else LABELS
    lines = [(k, f"{labels[k]}: {v}") for k, v in values.items()]
    if kind == "decoys":
        buyer = "29FAKEX9999Q1Z"
        lines.extend(
            [
                ("", f"Buyer GSTIN: {buyer + check_digit(buyer)}"),
                ("", "Due date: 2026-11-30"),
                ("", "Order number: BL-10001"),
            ]
        )
    rng.shuffle(lines)
    indices = {k: n for n, (k, _) in enumerate(lines, 1)}
    return Example(
        f"S{index + 1:02}",
        kind,
        [text for _, text in lines],
        {k: indices.get(k, 0) for k in LABELS},
    )


def challenge(extension=False):
    """The first twenty examples are frozen. The follow-up has its own cache."""
    indices = range(20, 100) if extension else range(20)
    return [fixture(i) for i in indices]


def _unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Duplicate keys")
    return dict(pairs)


def parse_ids(raw: str, size: int) -> dict[str, int]:
    ids = json.loads(raw, object_pairs_hook=_unique)
    if not isinstance(ids, dict) or set(ids) != set(LABELS):
        raise ValueError("Expected exactly six fields")
    if any(type(n) is not int or not 0 <= n <= size for n in ids.values()):
        raise ValueError("Out-of-range line pointer")
    return ids


def exact(lines):
    index = {text.partition(":")[0]: n for n, text in enumerate(lines, 1)}
    return {field: index.get(label, 0) for field, label in LABELS.items()}


def reasons(lines, ids):
    """Audit source pointers without consulting synthetic labels or gold positions."""
    if not ids:
        return ["invalid_output"]
    if 0 in ids.values():
        return ["missing"]
    if len(set(ids.values())) != len(ids):
        return ["reused_line"]
    values = {field: lines[n - 1].partition(":")[2].strip() for field, n in ids.items()}
    problems = []
    if not re.fullmatch(r"BL-\d{5}", values["number"]):
        problems.append("number")
    try:
        date.fromisoformat(values["issued"])
    except ValueError:
        problems.append("date")
    gst = values["supplier"]
    if (
        not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]", gst)
        or check_digit(gst[:-1]) != gst[-1]
    ):
        problems.append("supplier")
    amounts = [values[key] for key in ("subtotal", "tax", "total")]
    if not all(re.fullmatch(r"\d+\.\d{2}", v) for v in amounts):
        problems.append("amount")
    else:
        base, tax, total = map(Decimal, amounts)
        if min(base, tax, total) <= 0 or base + tax != total:
            problems.append("sum")
    return problems


def measure(item, raw, model=GEMMA):
    try:
        local = parse_ids(raw, len(item.lines))
    except ValueError:
        local = {}
    rules = exact(item.lines)
    results = {}
    for name, ids in (
        ("rules", rules),
        (model.name, local),
        ("fallback", rules if not reasons(item.lines, rules) else local),
    ):
        issues = reasons(item.lines, ids)
        missed = [key for key, n in item.truth.items() if ids.get(key) != n]
        results[name] = {
            "errors": missed,
            "review": issues,
            "unsafe": not issues and bool(missed or item.kind in {"missing", "bad_sum"}),
        }
    return results


def infer(item, generate, model=GEMMA):
    start = time.monotonic()
    try:
        response = generate(item.prompt(model), SCHEMA)
        raw = response.get("content", "")
        if (
            not isinstance(raw, str)
            or response.get("truncated")
            or response.get("stop_type") == "limit"
        ):
            raw = ""
        error = None
    except (OSError, RuntimeError, ValueError) as exc:
        raw = ""
        response = {}
        error = type(exc).__name__
    return {
        "id": item.key,
        "raw": raw,
        "error": error,
        "seconds": round(time.monotonic() - start, 3),
        "prompt_tokens": response.get("tokens_evaluated"),
        "output_tokens": response.get("tokens_predicted"),
    }


def fingerprint(items, model=GEMMA):
    config = {
        "items": [asdict(i) for i in items],
        "prompt": model.prompt,
        "settings": model.settings,
        "schema": SCHEMA,
        "weights": model.digest,
    }
    return hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()


def run(server, gguf, lock, model=GEMMA, *, extension=False):
    items = challenge(extension)
    cache = model.cache / fingerprint(items, model)
    cache.mkdir(parents=True, exist_ok=True)
    with gguf.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != model.digest:
            raise ValueError(f"Expected pinned {model.name} GGUF")
    for start in range(0, len(items), 4):
        missing = [i for i in items[start : start + 4] if not (cache / f"{i.key}.json").exists()]
        if not missing:
            continue
        with (
            exclusive(lock),
            runtime(server, gguf, cache / "runtime.log", model.settings) as generate,
        ):
            for item in missing:
                row = infer(item, generate, model)
                tmp = cache / f"{item.key}.tmp"
                tmp.write_text(json.dumps(row, indent=2))
                tmp.replace(cache / f"{item.key}.json")
                print(item.key, "recorded", row["seconds"], flush=True)
                if row["error"]:
                    break
        time.sleep(2)
    rows = [
        json.loads((cache / f"{item.key}.json").read_text())
        for item in items
        if (cache / f"{item.key}.json").exists()
    ]
    if len(rows) != len(items):
        raise RuntimeError(
            "Batch interrupted. Rerun to resume missing rows; errors remain counted."
        )
    output = cache / "predictions.json"
    output.write_text(
        json.dumps({"fingerprint": fingerprint(items, model), "rows": rows}, indent=2) + "\n"
    )
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-local", action="store_true", required=True)
    parser.add_argument("--extension", action="store_true", help="Run S21–S100 only")
    parser.add_argument("--server", type=Path, default=SERVER)
    parser.add_argument("--gguf", type=Path)
    parser.add_argument("--model", choices=MODELS, default="gemma")
    parser.add_argument("--lock", type=Path, default=Path("data/llm.lock"))
    args = parser.parse_args()
    chosen = MODELS[args.model]
    run(args.server, args.gguf or chosen.gguf, args.lock, chosen, extension=args.extension)
