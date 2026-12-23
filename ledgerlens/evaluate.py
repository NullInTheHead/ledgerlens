"""Paired document bootstrap, local policy analysis, and run provenance."""

import argparse
import json
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .models import CONFIG
from .pipeline import POLICIES, analyze, dataset, route
from .synthetic import digest


def record(case, label, policy, quality=CONFIG["quality"]):
    decision = route(case, policy, quality)
    invoice = decision["result"].invoice
    fields = [k for k, v in label.invoice.critical().items() if invoice.critical()[k] != v]
    proposal = decision["proposal"]
    high = proposal["status"] == "MATCHED_HIGH"
    links = [proposal["candidates"][0]["ref"]] if high else []
    if links != label.links:
        fields.append("settlement")
    return dict(
        name=Path(case["path"]).name,
        accepted=decision["decision"] == "PROPOSE",
        fields=fields,
        unsafe=bool(fields or label.defect),
        high=high,
        correct_link=high and links == label.links,
        linked=bool(label.links),
        defect=label.defect,
        flagged=bool(decision["findings"]),
        mode=case["doc"].mode,
        seconds=decision["seconds"],
        backend=decision["result"].backend,
        reasons=decision["reasons"],
    )


def ratios(rows, indices):
    accepted = np.asarray([r["accepted"] for r in rows])
    wrong = np.asarray([r["unsafe"] for r in rows]) & accepted
    n = accepted[indices].sum(axis=1)
    errors = wrong[indices].sum(axis=1)
    return (
        n / len(rows),
        np.divide(errors, n, out=np.full(len(n), np.nan), where=n > 0),
        errors * 1000 / len(rows),
    )


def interval(samples):
    return np.nanpercentile(samples, [2.5, 97.5]).tolist() if np.isfinite(samples).any() else None


def summarize(rows, samples):
    proposals = [r for r in rows if r["accepted"]]
    errors = sum(r["unsafe"] for r in proposals)

    def ratio(x, y):
        return x / y if y else None

    defective = [r for r in rows if r["defect"]]
    clean = [r for r in rows if not r["defect"]]
    n = len(rows)
    return dict(
        accepted=len(proposals),
        unsafe=errors,
        wrong_fields=sum(bool(r["fields"]) for r in proposals),
        coverage=len(proposals) / n,
        aer=ratio(errors, len(proposals)),
        upper_three=min(1, 3 / len(proposals)) if proposals and not errors else None,
        per_1000=1000 * errors / n,
        intervals=[interval(x) for x in samples],
        misses=dict(Counter(f for r in rows for f in r["fields"])),
        failures_by_mode=dict(Counter(r["mode"] for r in rows if r["fields"])),
        defect_recall=ratio(sum(r["flagged"] for r in defective), len(defective)),
        false_alarm=ratio(sum(r["flagged"] for r in clean), len(clean)),
        match_precision=ratio(sum(r["correct_link"] for r in rows), sum(r["high"] for r in rows)),
        match_recall=ratio(sum(r["correct_link"] for r in rows), sum(r["linked"] for r in rows)),
        latency_ms=(np.percentile([r["seconds"] for r in rows], [50, 95]) * 1000).tolist(),
    )


def pct(v):
    return "—" if v is None else f"{v:.1%}"


def bounds(v, ci):
    return "—" if ci is None else f"{pct(v)} [{pct(ci[0])}, {pct(ci[1])}]"


def report(folder, results, split, n):
    lines = [
        f"# Synthetic {split} · {n} documents",
        "",
        "Intervals use 10,000 paired document resamples. Unsafe accepts include "
        "planted source defects. Automated error is undefined with no proposals.",
        "",
        "|Policy|Coverage (95% CI)|Unsafe / proposed (95% CI)|Wrong per 1,000 (95% CI)|"
        "Rule of three upper bound|Median / p95 ms|",
        "|---|---|---|---|---|---|",
    ]
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="900" height="410" '
        'viewBox="0 0 900 410"><rect width="100%" height="100%" fill="#fafaf7"/>'
        '<g font-family="sans-serif" fill="#173d39">'
        '<text x="30" y="37" font-size="21">Coverage and unsafe accepts · synthetic '
        + split
        + "</text>"
    ]
    ytop = max([0.12] + [r["intervals"][1][1] for r in results.values() if r["aer"] is not None])

    def x(p):
        return 80 + 510 * p

    def y(p):
        return 330 - 234 * p / ytop

    for j in range(6):
        svg.append(
            f'<path d="M80 {y(ytop * j / 5)}H590" stroke="#d5e3dd"/>'
            f'<text x="15" y="{y(ytop * j / 5) + 5}">{pct(ytop * j / 5)}</text>'
            f'<text x="{x(j / 5) - 12}" y="357">{j * 20}%</text>'
        )
    svg.append('<text x="80" y="76">Unsafe / proposed</text><text x="288" y="387">Coverage</text>')
    for k, (name, r) in enumerate(results.items()):
        a, b, c = r["intervals"]
        med, tail = r["latency_ms"]
        lines.append(
            f"|{name}|{bounds(r['coverage'], a)}|{bounds(r['aer'], b)}|"
            f"{r['per_1000']:.1f} [{c[0]:.1f}, {c[1]:.1f}]|"
            f"{pct(r['upper_three'])}|{med:.1f} / {tail:.1f}|"
        )
        color = ["#687477", "#ae4c29", "#2569b6", "#236547", "#965cb7", "#c58300"][k]
        svg.append(
            f'<text x="635" y="{116 + k * 36}" fill="{color}">{name} · '
            f"{pct(r['coverage'])} / {pct(r['aer'])}</text>"
        )
        if b:
            u, v = x(r["coverage"]), y(r["aer"])
            svg.append(
                f'<path d="M{x(a[0])} {v}H{x(a[1])} M{u} {y(b[0])}V{y(b[1])}" '
                f'stroke="{color}" stroke-width="2"/><circle cx="{u}" cy="{v}" '
                f'r="{12 - k}" stroke="{color}" fill="none" stroke-width="2"/>'
            )
    svg.append("</g></svg>")
    (folder / "plot.svg").write_text("".join(svg))
    lines += [
        "",
        "![Coverage vs error](plot.svg)",
        "",
        "All routes use local compute. Intervals can overlap and coincident points share "
        "a location. A zero-error bootstrap can be degenerate. Use the rule-of-three column "
        "as a rough upper bound. No estimate of human throughput. Latency includes ingestion "
        "and selected pipeline stages, excluding shared bank setup, UI and review.",
    ]
    (folder / "report.md").write_text("\n".join(lines) + "\n")


def run(split, allow):
    records, bank = dataset(split, allow_test=allow)
    n = len(records)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    folder = Path("reports", split, stamp)
    folder.mkdir(parents=True, exist_ok=False)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    manifest = dict(
        commit=commit,
        dataset=digest(Path(f"docs/{split}.json").read_bytes()),
        config=CONFIG,
        backend="RapidOCR PP-OCRv6 + TF-IDF cosine 1NN / exact header rules",
        timestamp=stamp,
        seed=187,
    )
    (folder / "run.json").write_text(json.dumps(manifest, indent=2))
    if split == "test":
        with Path("docs/test-runs.log").open("a") as f:
            f.write(f"{stamp} {commit} frozen policy evaluation\n")
    cases = analyze([p for p, _ in records], bank)
    indices = np.random.default_rng(187).integers(0, n, (10000, n))
    samples = {}
    metrics = {}
    for name in POLICIES:
        rows = [record(c, label, name) for c, (_, label) in zip(cases, records, strict=True)]
        (folder / (name.replace(" ", "_") + ".json")).write_text(json.dumps(rows, indent=2))
        samples[name] = ratios(rows, indices)
        metrics[name] = summarize(rows, samples[name])
    for name, m in metrics.items():
        m["paired_vs_local"] = [
            interval(a - b) for a, b in zip(samples[name], samples["Local"], strict=True)
        ]
    if split == "dev":
        sweep = {}
        for q in [0, 0.8, 0.88, 0.94, 0.98, 1]:
            rows = [
                record(c, label, "Quality gate", q)
                for c, (_, label) in zip(cases, records, strict=True)
            ]
            sweep[q] = [
                sum(r["accepted"] for r in rows),
                sum(r["accepted"] and r["unsafe"] for r in rows),
            ]
        (folder / "sweep.json").write_text(json.dumps(sweep, indent=2))
    (folder / "metrics.json").write_text(json.dumps(metrics, indent=2))
    report(folder, metrics, split, n)
    print((folder / "report.md").read_text())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--allow-test", action="store_true")
    args = parser.parse_args()
    run(args.split, args.allow_test)
