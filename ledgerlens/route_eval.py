"""Replay routing from fixed readings. Labels enter only when scoring an outcome."""

import math
from collections import Counter
from dataclasses import dataclass
from itertools import product

import numpy as np
from sklearn.metrics import roc_auc_score

from .decide import decide, match, validate
from .evaluate import interval, ratios, summarize
from .extract import Document, extract
from .models import CONFIG, Label, Payment
from .route_models import evidence, fingerprint, materialize, valid

N_RESAMPLES = 10_000
SEED = 120


@dataclass(frozen=True)
class Policy:
    first: str
    escalate: bool = False
    repeat: bool = False


POLICIES = {
    "R0": Policy("review"),
    "R1": Policy("rules"),
    "R2": Policy("gemini"),
    "R3": Policy("qwen"),
    "R4": Policy("qwen", True),
    "R5": Policy("qwen", True, True),
    "R6": Policy("qwen", True, True),
    "Rules first": Policy("rules", True),
}


def verify(row, name, doc, mode):
    if row["id"] != name or row["mode"] != mode or row["fingerprint"] != fingerprint(doc, mode):
        raise ValueError("Mismatched reading")
    attempts = row["attempts"]
    if not 1 <= len(attempts) <= 2:
        raise ValueError("Invalid attempt count")
    for i, item in enumerate(attempts):
        if not math.isfinite(item["seconds"]) or item["seconds"] < 0:
            raise ValueError("Invalid latency")
        if i and attempts[i - 1].get("error") != "malformed":
            raise ValueError("Unauthorized retry")
        if item.get("error"):
            if item["values"] is not None or (item["error"] == "malformed" and len(attempts) != 2):
                raise ValueError("Inconsistent failed attempt")
        elif not valid(item["values"], len(evidence(doc, mode))):
            raise ValueError("Invalid pointers")
    return attempts


def prepare(data, split, readings):
    bank = [Payment.model_validate(p) for p in data["banks"][split]]
    cases = []
    for sample in data["samples"]:
        name = sample["id"]
        if not name.startswith(split + "-"):
            continue
        doc = Document.model_validate(sample["document"])
        modes = ["qwen", "reverse", "gemini"]
        if split == "dev" and len(cases) < 4:
            modes.append("image")
        results = {"rules": extract(doc, "rules")}
        calls = {"rules": [], "review": []}
        for mode in modes:
            attempts = verify(readings[name][mode], name, doc, mode)
            calls[mode] = attempts
            results[mode] = materialize(doc, mode, attempts[-1]["values"])
        cases.append(
            dict(
                id=name,
                doc=doc,
                read=sample["read_seconds"],
                results=results,
                calls=calls,
                label=Label.model_validate(sample["label"]),
            )
        )
    return cases, bank


def disagreement(case):
    results = case["results"]
    return results["qwen"].invoice.critical() != results["reverse"].invoice.critical()


def select(case, policy, history):
    """A policy sees only the readings it would have requested, plus its earlier invoices."""
    modes = [policy.first]
    first = case["results"][policy.first]
    if policy.escalate:
        trouble = bool(first.conflicts) or any(
            f.severity != "info" for f in validate(first, case["doc"], history)
        )
        if policy.repeat:
            modes.append("reverse")
            other = case["results"]["reverse"]
            trouble |= disagreement(case) or "invalid_response" in other.conflicts
        if trouble:
            modes.append("gemini")
    return modes


def evaluate(cases, bank, name, thresholds=None):
    policy = POLICIES[name]
    cfg = CONFIG | (thresholds or {})
    review = policy.first == "review" or cfg.get("review_only")
    chosen, invoices = [], []
    for case in cases:
        modes = ["review"] if review else select(case, policy, invoices)
        chosen.append(modes)
        if not review:
            invoices.append(case["results"][modes[-1]].invoice)

    rows = []
    for i, (case, modes) in enumerate(zip(cases, chosen, strict=True)):
        doc, label = case["doc"], case["label"]
        hosted = case["calls"]["gemini"] if "gemini" in modes else []
        row = dict(
            id=case["id"],
            route=modes,
            mode=doc.mode,
            hosted=len(hosted),
            tokens=sum(
                (a.get("tokens_evaluated") or 0) + (a.get("tokens_predicted") or 0) for a in hosted
            ),
            seconds=round(
                case["read"] + sum(a["seconds"] for m in modes for a in case["calls"][m]), 5
            ),
            defect=label.defect,
            linked=bool(label.links),
            high=False,
            correct_link=False,
            accepted=False,
            flagged=False,
            unsafe=False,
            fields=[],
            reasons=["R_SHADOW"],
        )
        if not review:
            result = case["results"][modes[-1]]
            findings = validate(result, doc, invoices[:i])
            proposal = match(result.invoice, bank, invoices, cfg)
            decision = decide(result, doc, findings, proposal, quality=cfg["quality"])
            high = proposal["status"] == "MATCHED_HIGH"
            refs = [proposal["candidates"][0]["ref"]] if high else []
            truth = label.invoice.critical()
            got = result.invoice.critical()
            misses = [k for k in truth if got[k] != truth[k]]
            if refs != label.links:
                misses.append("settlement")
            row.update(
                accepted=decision["decision"] == "PROPOSE",
                fields=misses,
                high=high,
                correct_link=high and refs == label.links,
                flagged=bool(findings),
                unsafe=bool(misses or label.defect),
                reasons=decision["reasons"],
            )
        rows.append(row)
    return rows


def choose_thresholds(cases, bank):
    sweep = []
    for q, margin in product((0, 0.88, 0.95, 0.99), (0.05, 0.10, 0.20)):
        thresholds = dict(quality=q, margin=margin)
        proposals = [r for r in evaluate(cases, bank, "R6", thresholds) if r["accepted"]]
        sweep.append(
            dict(**thresholds, n=len(proposals), errors=sum(r["unsafe"] for r in proposals))
        )
    eligible = [s for s in sweep if s["errors"] == 0]
    if not eligible:
        return {"review_only": True}, sweep
    best = max(eligible, key=lambda s: (s["n"], s["quality"], s["margin"]))
    return {k: best[k] for k in ("quality", "margin")}, sweep


def summaries(routes):
    n = len(routes["R0"])
    indices = np.random.default_rng(SEED).integers(n, size=(N_RESAMPLES, n))
    results, samples = {}, {}
    for name, rows in routes.items():
        basic = ratios(rows, indices)
        result = summarize(rows, basic)
        metrics = dict(zip(("coverage", "aer", "per_1000"), basic, strict=True))
        result["reasons"] = dict(Counter(reason for r in rows for reason in r["reasons"]))
        result["requests"] = sum(r["hosted"] for r in rows)
        result["reported_tokens"] = sum(r["tokens"] for r in rows)
        for key in ("hosted", "seconds"):
            values = np.array([r[key] for r in rows])
            metrics[key] = values[indices].mean(axis=1)
            result[key] = float(values.mean())
            result[key + "_ci"] = interval(metrics[key])
        samples[name] = metrics
        results[name] = result
    for name, metrics in samples.items():
        results[name]["paired"] = {
            ref: {
                key: dict(
                    difference=(
                        None
                        if None in (results[name][key], results[ref][key])
                        else results[name][key] - results[ref][key]
                    ),
                    interval=interval(metric - samples[ref][key]),
                )
                for key, metric in metrics.items()
            }
            for ref in ("R2", "R3")
        }
    return results


def diagnostics(cases, routes):
    """Compare predictions before filtering. Stratify by answered vs missing readings."""
    eligible, images = [], []
    errors = Counter()
    for case in cases:
        truth = case["label"].invoice.critical()
        for mode in ("gemini", "qwen", "reverse", "rules"):
            errors[mode] += int(case["results"][mode].invoice.critical() != truth)
        if "image" in case["results"]:
            images.append(
                {m: case["results"][m].invoice.critical() == truth for m in ("gemini", "image")}
            )
        first, second = (case["calls"][m][-1]["values"] for m in ("qwen", "reverse"))
        if first is not None and second is not None:
            eligible.append(
                (case["results"]["qwen"].invoice.critical() != truth, disagreement(case), first[-1])
            )
    bins = []
    for lo, hi in ((0, 3), (4, 6), (7, 8), (9, 10)):
        group = [item for item in eligible if lo <= item[2] <= hi]
        bins.append(dict(low=lo, high=hi, n=len(group), errors=sum(item[0] for item in group)))
    auc = None
    if len({item[0] for item in eligible}) == 2:
        y, disagree, confidence = zip(*eligible, strict=True)
        auc = dict(
            disagreement=float(roc_auc_score(y, disagree)),
            low_confidence=float(roc_auc_score(y, [-c for c in confidence])),
        )
    accepted = {m: [r for r in routes[m] if r["accepted"]] for m in ("R2", "R3", "R4")}
    n = min(len(v) for v in accepted.values())
    return dict(
        critical_errors=dict(errors),
        image_pairs=images,
        eligible=len(eligible),
        confidence_bins=bins,
        auc=auc,
        matched_n=n,
        matched_errors={m: sum(r["unsafe"] for r in rows[:n]) for m, rows in accepted.items()},
    )


def analyze(cases, bank, thresholds):
    routes = {m: evaluate(cases, bank, m, thresholds if m == "R6" else None) for m in POLICIES}
    return dict(rows=routes, results=summaries(routes), diagnostics=diagnostics(cases, routes))
