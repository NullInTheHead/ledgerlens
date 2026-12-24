"""Render the decision trade-off and diagnostic findings without a plotting dependency."""

from .evaluate import pct

LABELS = {
    "R0": "Human review",
    "R1": "Exact labels",
    "R2": "Gemini",
    "R3": "Qwen",
    "R4": "Validation fallback",
    "R5": "Plus disagreement",
    "R6": "Tuned on development",
    "Rules first": "Rules then Gemini",
}


def estimate(point, bounds):
    if point is None or bounds is None:
        return "—"
    return f"{pct(point)} ({pct(bounds[0])}–{pct(bounds[1])})"


def chart(results):
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 930 450" role="img">',
        "<title>Proposal coverage and hosted requests per invoice with 95% intervals</title>",
        '<rect width="930" height="450" rx="14" fill="#102232"/>',
        '<g font-family="system-ui,sans-serif" fill="#e8f2f7" font-size="14">',
        '<text x="24" y="34" font-size="18" font-weight="600">Synthetic test · 100 invoices</text>',
    ]
    limit = max(1, max(r["hosted_ci"][1] for r in results.values()))
    for x, title, cap in [(280, "Proposal coverage", 1), (620, "Requests per invoice", limit)]:
        svg.append(f'<text x="{x}" y="69" font-weight="600">{title}</text>')
        for t in (0, 0.5, 1):
            pos = x + 200 * t
            tick = pct(t) if x == 280 else f"{cap * t:.2f}"
            svg.extend(
                [
                    f'<path d="M{pos} 84v300" stroke="#385063"/>',
                    f'<text x="{pos}" y="403" text-anchor="middle">{tick}</text>',
                ]
            )
    for i, (name, r) in enumerate(results.items()):
        y = 99 + 38 * i
        label = f"{name} · {LABELS[name]}" if name != "Rules first" else LABELS[name]
        svg.append(f'<text x="24" y="{y + 5}">{label}</text>')
        for x, color, key, cap, ci in [
            (280, "#53ddc4", "coverage", 1, r["intervals"][0]),
            (620, "#ffbf71", "hosted", limit, r["hosted_ci"]),
        ]:
            point = r[key]
            lo, hi = (x + 200 * t / cap for t in ci)
            dot = x + 200 * point / cap
            txt = pct(point) if x == 280 else f"{point:.2f}"
            svg.extend(
                [
                    f'<path d="M{lo} {y}H{hi}" stroke="{color}" stroke-width="4"/>',
                    f'<circle cx="{dot}" cy="{y}" r="5" fill="{color}"/>',
                    f'<text x="{x + 222}" y="{y + 5}" fill="{color}">{txt}</text>',
                ]
            )
    svg.append('<text x="24" y="433">Bars show paired document bootstrap 95% intervals.</text>')
    return "\n".join([*svg, "</g></svg>", ""])


def verdicts(test):
    results, diag = test["results"], test["diagnostics"]
    matched = diag["matched_n"]
    hb = "Equal-coverage error is undefined because a compared policy made no proposals."
    if matched:
        counts = ", ".join(f"{k} {v}/{matched}" for k, v in diag["matched_errors"].items())
        hb = f"Unsafe proposals at equal count were {counts}. Case mix can still differ."
    hosted, routed = results["R2"], results["R4"]
    change = routed["requests"] - hosted["requests"]
    delta = routed["paired"]["R2"]["coverage"]
    hc = (
        f"R4 used {routed['requests']} requests against {hosted['requests']} for R2 "
        f"({change:+d}). Its paired change in coverage was "
        f"{estimate(delta['difference'], delta['interval'])}. "
    )
    if change >= 0:
        hc += "The validation fallback did not save calls."
    else:
        hc += "Fewer calls do not establish equal safety or a cash saving."
    hd = (
        f"Both readings were well formed for {diag['eligible']} documents. "
        "AUROC needs both correct and incorrect extractions."
    )
    if diag["auc"]:
        auc = diag["auc"]
        hd += (
            f" Error detection AUROC was {auc['disagreement']:.3f} for disagreement "
            f"and {auc['low_confidence']:.3f} for low confidence."
        )
    else:
        hd += " The comparison is inconclusive."
    return [
        f"**HB · Equal coverage** — {hb}",
        "",
        f"**HC · Calls** — {hc}",
        "",
        f"**HD · Disagreement** — {hd}",
    ]


def report(dev, test, thresholds):
    lines = [
        "# What does a second model buy?",
        "",
        "This is a separate synthetic replication with 20 development and 100 test invoices. "
        "The original settlement study remains frozen. No payment was authorized.",
        "",
        "[Protocol](protocol.md) · [Run manifest](run.json) · [Per-invoice results](test.json) "
        "· [Development sweep](freeze.json) · [Saved responses](test-readings.json)",
        "",
        "![Routing coverage and request volume with uncertainty](routing.svg)",
        "",
        "## Held-out decision outcomes",
        "",
        "| Policy | Proposals | Coverage (95%) | Unsafe | AER | Upper bound if zero | Calls |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for key, r in test["results"].items():
        coverage = estimate(r["coverage"], r["intervals"][0])
        aer = estimate(r["aer"], r["intervals"][1]) if r["unsafe"] else pct(r["aer"])
        lines.append(
            f"| {key} · {LABELS[key]} | {r['accepted']} | {coverage} | {r['unsafe']} | "
            f"{aer} | {pct(r['upper_three'])} | {r['requests']} |"
        )
    lines.extend(
        [
            "",
            "AER divides unsafe proposals by proposals. A dash indicates an empty denominator "
            "or an inapplicable bound. For zero events a bootstrap cannot expose new errors. "
            "The last risk column instead shows the approximate rule-of-three ceiling. "
            "Proposals are simulations, and shared layouts limit independence.",
            "",
            "## Work per invoice",
            "",
            "| Policy | Calls (95%) | Reported tokens | Mean seconds (95%) | Wrong per 1,000 |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for key, r in test["results"].items():
        requests = f"{r['hosted']:.2f} ({r['hosted_ci'][0]:.2f}–{r['hosted_ci'][1]:.2f})"
        time = f"{r['seconds']:.2f} ({r['seconds_ci'][0]:.2f}–{r['seconds_ci'][1]:.2f})"
        lines.append(
            f"| {key} | {requests} | {r['reported_tokens']:,} | {time} | {r['per_1000']:.0f} |"
        )
    lines.extend(
        [
            "",
            "Each route reuses recorded answers and pays for its own simulated calls including "
            "malformed retries. Token totals exclude unavailable counts. Actual paid spend was ₹0. "
            "Time adds document reading and selected model calls in sequence. It excludes startup, "
            "queueing, human work and deterministic checks. R0 includes ingestion only. "
            "The JSON contains paired differences against R2 and R3 from 10,000 resamples.",
            "",
            "## Hypotheses",
            "",
            *verdicts(test),
            "",
            "For offline use R1 and R3 make no network calls. Review their coverage before "
            "choosing either. For a strict risk limit compare the upper bounds with the limit. "
            "The safe default remains human review when evidence is insufficient.",
            "",
            "## Where extraction failed",
            "",
            "Critical discrepancies before applying validation or matching include a missing value "
            "when it was present, a wrong value or a spurious value. Each invoice counts once.",
            "",
            "| Split | Rules | Gemini | Qwen | Reordered Qwen |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for name, run in [("Dev", dev), ("Test", test)]:
        counts = run["diagnostics"]["critical_errors"]
        lines.append(
            f"| {name} | "
            + " | ".join(str(counts[k]) for k in ("rules", "gemini", "qwen", "reverse"))
            + " |"
        )
    pairs = dev["diagnostics"]["image_pairs"]
    lines.extend(
        [
            "",
            f"On the first four development invoices, Gemini matched all critical fields for "
            f"{sum(p['gemini'] for p in pairs)}/4 using text and "
            f"{sum(p['image'] for p in pairs)}/4 with the synthetic page added. "
            "Both arms select text spans. Four cases cannot establish a multimodal advantage.",
            "",
            f"R6 used the development choice `{thresholds}`. Confidence is self-reported on 0–10 "
            "and covers only pairs of well-formed outputs.",
            "",
            "| Confidence | Invoices | Critical errors | Observed accuracy |",
            "|---|---:|---:|---:|",
        ]
    )
    for b in test["diagnostics"]["confidence_bins"]:
        rate = pct(1 - b["errors"] / b["n"]) if b["n"] else "—"
        lines.append(f"| {b['low']}–{b['high']} | {b['n']} | {b['errors']} | {rate} |")
    lines.extend(
        [
            "",
            "## Limits",
            "",
            "These are new values from familiar simulation families. Rows, taxes and currency "
            "share deterministic code. No arm independently transcribed entire tables. Identical "
            "prompts with reversed line order test order sensitivity. They do not provide "
            "an independent second model. No pilot or real financial data enters this comparison.",
            "",
        ]
    )
    return "\n".join(lines)
