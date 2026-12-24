"""Freeze on development, score once, then reproduce from the published reading cache."""

import argparse
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from .route_data import ROOT, SPLITS
from .route_eval import N_RESAMPLES, SEED, analyze, choose_thresholds, prepare
from .route_models import CACHE, EXPECTED, MODEL_ID, QWEN, cohort
from .route_report import chart, report
from .synthetic import digest

FREEZE = ROOT / "freeze.json"
MANIFEST = ROOT / "run.json"


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"


def version():
    return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()


def code_hashes():
    modules = (
        "route_models.py",
        "route_eval.py",
        "route_data.py",
        "models.py",
        "policy.json",
        "decide.py",
        "synthetic.py",
        "extract.py",
        "evaluate.py",
    )
    paths = [Path("ledgerlens") / name for name in modules] + [ROOT / "protocol.md"]
    return {str(path): digest(path.read_bytes()) for path in paths}


def provenance():
    return dict(
        timestamp=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        git=version(),
        cohort=EXPECTED,
        code=code_hashes(),
        machine=platform.machine(),
        system=platform.system(),
        python=sys.version.split()[0],
        models=[QWEN.digest, MODEL_ID],
        resamples=N_RESAMPLES,
        seed=SEED,
        splits=SPLITS,
    )


def collect_readings(data, split):
    readings = {}
    for sample in data["samples"]:
        name = sample["id"]
        if not name.startswith(split + "-"):
            continue
        modes = ["qwen", "reverse", "gemini"]
        if split == "dev" and len(readings) < 4:
            modes.append("image")
        readings[name] = {}
        for mode in modes:
            folder = "local" if mode in ("qwen", "reverse") else "remote"
            path = CACHE / folder / f"{mode}-{name}.json"
            readings[name][mode] = json.loads(path.read_text())
    if len(readings) != SPLITS[split][0]:
        raise ValueError("Incomplete reading archive")
    return readings


def write_once(path, text):
    with path.open("x") as f:
        f.write(text)


def freeze_dev():
    data = cohort()
    readings = collect_readings(data, "dev")
    cases, bank = prepare(data, "dev", readings)
    choice, sweep = choose_thresholds(cases, bank)
    dev = analyze(cases, bank, choice)
    record = dict(
        **provenance(),
        thresholds=choice,
        sweep=sweep,
        readings=digest(encode(readings).encode()),
        results=digest(encode(dev).encode()),
    )
    write_once(ROOT / "dev-readings.json", encode(readings))
    write_once(ROOT / "dev.json", encode(dev))
    write_once(FREEZE, json.dumps(record, indent=2) + "\n")


def frozen():
    record = json.loads(FREEZE.read_text())
    if record["cohort"] != EXPECTED or record["code"] != code_hashes():
        raise ValueError("The frozen scoring code or input has changed")
    for filename, key in [("dev.json", "results"), ("dev-readings.json", "readings")]:
        if digest((ROOT / filename).read_bytes()) != record[key]:
            raise ValueError("Development artifact changed")
    return record


def outputs(data, freeze, readings):
    cases, bank = prepare(data, "test", readings)
    test = analyze(cases, bank, freeze["thresholds"])
    dev = json.loads((ROOT / "dev.json").read_text())
    return {
        "test.json": encode(test),
        "routing.svg": chart(test["results"]),
        "report.md": report(dev, test, freeze["thresholds"]),
    }


def score_test():
    freeze = frozen()
    data = cohort()
    readings = collect_readings(data, "test")
    encoded = encode(readings)
    record = dict(
        **provenance(),
        evaluations=1,
        freeze=digest(FREEZE.read_bytes()),
        readings=digest(encoded.encode()),
        thresholds=freeze["thresholds"],
    )
    # The exclusive counter is written before any held-out label can be scored.
    write_once(MANIFEST, json.dumps(record, indent=2) + "\n")
    write_once(ROOT / "test-readings.json", encoded)
    for name, text in outputs(data, freeze, readings).items():
        write_once(ROOT / name, text)


def check():
    data, freeze = cohort(), frozen()
    dev = json.loads((ROOT / "dev-readings.json").read_text())
    cases, bank = prepare(data, "dev", dev)
    choice, sweep = choose_thresholds(cases, bank)
    if choice != freeze["thresholds"] or sweep != freeze["sweep"]:
        raise ValueError("Threshold search has drifted")
    if encode(analyze(cases, bank, choice)) != (ROOT / "dev.json").read_text():
        raise ValueError("Development metrics have drifted")
    if not MANIFEST.exists():
        print("Development sweep and freeze verified")
        return
    record = json.loads(MANIFEST.read_text())
    raw = (ROOT / "test-readings.json").read_bytes()
    if (
        record["evaluations"] != 1
        or record["freeze"] != digest(FREEZE.read_bytes())
        or record["readings"] != digest(raw)
        or record["code"] != freeze["code"]
        or record["thresholds"] != choice
        or record["cohort"] != EXPECTED
    ):
        raise ValueError("Run manifest mismatch")
    for name, text in outputs(data, freeze, json.loads(raw)).items():
        if (ROOT / name).read_text() != text:
            raise ValueError(f"Stale output: {name}")
    print("Reproduced development and test outputs without model calls")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--freeze-dev", action="store_true")
    actions.add_argument("--score-test-once", action="store_true")
    actions.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.freeze_dev:
        freeze_dev()
    elif args.score_test_once:
        score_test()
    else:
        check()
