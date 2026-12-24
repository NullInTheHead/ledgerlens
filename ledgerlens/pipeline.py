"""All policy variants consume the same extraction and match evidence."""

import csv
import json
from pathlib import Path
from time import perf_counter

from .decide import decide, match, validate
from .extract import extract, ingest
from .models import CONFIG, Label, Payment
from .synthetic import digest

POLICIES = ["Review all", "Rules", "Local", "Fallback", "Consensus", "Quality gate"]


def dataset(split, root=Path("data"), allow_test=False):
    if split not in ("dev", "test") or (split == "test" and not allow_test):
        raise ValueError("Frozen test set requires explicit access")
    folder = root / split
    spec = json.loads(Path(f"docs/{split}.json").read_text())
    statement = folder / "bank.csv"
    if digest(statement.read_bytes()) != spec.pop("bank.csv"):
        raise ValueError("Bank statement changed")
    with statement.open() as f:
        bank = [Payment.model_validate(row) for row in csv.DictReader(f)]
    records = []
    for filename, hashes in spec.items():
        path = folder / filename
        label = path.with_suffix(".json").read_bytes()
        if [digest(path.read_bytes()), digest(label)] != hashes:
            raise ValueError(f"Changed fixture: {filename}")
        records.append((path, Label.model_validate_json(label)))
    return records, bank


def read_case(path, blob, cache=None):
    start = perf_counter()
    doc = ingest(blob, cache)
    read_time = perf_counter() - start
    case = dict(path=str(path), doc=doc, read_time=read_time)
    for backend in ["rules", "local"]:
        start = perf_counter()
        extraction = extract(doc, backend)
        case[backend] = dict(result=extraction, seconds=perf_counter() - start)
    return case


def assess(cases, bank, history=()):
    """Prior desk entries are evidence for new uploads. Their own decisions stay frozen."""
    for backend in ["rules", "local"]:
        invoices = [case[backend]["result"].invoice for case in cases]
        peers = [*history, *invoices]
        for index, case in enumerate(cases):
            start = perf_counter()
            candidate = case[backend]
            proposal = match(invoices[index], bank, peers)
            if trace := case.get("trace"):
                matched = perf_counter()
            findings = validate(candidate["result"], case["doc"], peers[: len(history) + index])
            candidate.update(proposal=proposal, findings=findings)
            end = perf_counter()
            candidate["seconds"] += end - start
            if trace:
                trace.record(backend + ".match", start, matched)
                trace.record(backend + ".validate", matched, end)
    return cases


def analyze(paths, bank, cache=None):
    return assess([read_case(path, path.read_bytes(), cache) for path in paths], bank)


def route(case, policy="Fallback", quality=CONFIG["quality"]):
    if policy not in POLICIES:
        raise ValueError(policy)

    def decision(data, disagree=False, q=0):
        return decide(data["result"], case["doc"], data["findings"], data["proposal"], disagree, q)

    rules, local = case["rules"], case["local"]
    choice = local
    seconds = case["read_time"]
    if policy == "Rules" or (policy == "Fallback" and decision(rules)["decision"] == "PROPOSE"):
        choice = rules
    if (policy == "Fallback" and choice is local) or policy == "Consensus":
        seconds += rules["seconds"]
    inconsistent = rules["result"].invoice.critical() != local["result"].invoice.critical()
    outcome = decision(
        choice,
        policy == "Consensus" and inconsistent,
        quality if policy == "Quality gate" else 0,
    )
    if policy == "Review all":
        outcome.update(decision="REVIEW", reasons=["R_SHADOW"])
    return {**choice, **outcome, "policy": policy, "seconds": seconds + choice["seconds"]}
