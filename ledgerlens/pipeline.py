"""All policy variants consume the same extraction and match evidence."""

import csv
import json
from pathlib import Path
from time import perf_counter

from .decide import match, validate, decide
from .extract import extract, ingest
from .models import Payment, Label, CONFIG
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


def analyze(paths, bank, cache=None):
    cases = []
    for p in paths:
        start = perf_counter()
        doc = ingest(p.read_bytes(), cache)
        read_time = perf_counter() - start
        case = dict(path=str(p), doc=doc, read_time=read_time)
        for backend in ["rules", "local"]:
            start = perf_counter()
            extraction = extract(doc, backend)
            case[backend] = dict(result=extraction, seconds=perf_counter() - start)
        cases.append(case)
    for backend in ["rules", "local"]:
        invoices = [c[backend]["result"].invoice for c in cases]
        for n, c in enumerate(cases):
            start = perf_counter()
            r = c[backend]
            proposal = match(invoices[n], bank, invoices)
            findings = validate(r["result"], c["doc"], invoices[:n])
            r.update(proposal=proposal, findings=findings)
            r["seconds"] += perf_counter() - start
    return cases


def route(c, policy="Fallback", quality=CONFIG["quality"]):
    if policy not in POLICIES:
        raise ValueError(policy)

    def decision(data, disagree=False, q=0):
        return decide(
            data["result"], c["doc"], data["findings"], data["proposal"], disagree, q
        )

    rules, local = c["rules"], c["local"]
    choice = local
    seconds = c["read_time"]
    if policy == "Rules" or (
        policy == "Fallback" and decision(rules)["decision"] == "PROPOSE"
    ):
        choice = rules
    if (policy == "Fallback" and choice is local) or policy == "Consensus":
        seconds += rules["seconds"]
    inconsistent = (
        rules["result"].invoice.critical() != local["result"].invoice.critical()
    )
    d = decision(
        choice,
        policy == "Consensus" and inconsistent,
        quality if policy == "Quality gate" else 0,
    )
    if policy == "Review all":
        d.update(decision="REVIEW", reasons=["R_SHADOW"])
    return {**choice, **d, "policy": policy, "seconds": seconds + choice["seconds"]}
