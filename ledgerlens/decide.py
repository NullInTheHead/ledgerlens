import re
from datetime import date
from difflib import SequenceMatcher
from itertools import combinations, islice

from num2words import num2words
from pydantic import BaseModel

from .models import CONFIG, check_digit, tax
from .extract import parse


class Finding(BaseModel):
    code: str
    severity: str
    message: str


def validate(result, doc, history=(), cfg=CONFIG):
    i = result.invoice
    out = []
    tol = cfg["tolerance"]

    def flag(n, message, severity="error"):
        out.append(Finding(code=f"V{n:02}", severity=severity, message=message))

    if (
        any(
            getattr(i, k) is None
            for k in (
                "number",
                "issued",
                "supplier",
                "gstin",
                "buyer",
                "place",
                "subtotal",
                "total",
                "cgst",
                "sgst",
                "igst",
                "rounding",
            )
        )
        or not i.items
    ):
        flag(1, "Required fields or line items missing")
    if not re.fullmatch(
        "[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]", i.gstin or ""
    ):
        flag(2, "Supplier identifier has invalid format")
    elif check_digit(i.gstin[:-1]) != i.gstin[-1]:
        flag(3, "Supplier check character mismatch", "warn")
    if i.gstin and i.gstin[:2] not in cfg["states"]:
        flag(4, "State outside simulation", "warn")
    if i.gstin and i.place and i.taxes is not None:
        if (i.place == i.gstin[:2] and (i.igst or abs(i.cgst - i.sgst) > 1)) or (
            i.place != i.gstin[:2] and (i.cgst or i.sgst)
        ):
            flag(5, "Tax split inconsistent with place code")
    if any(abs(x.qty * x.price - x.discount - x.taxable) > tol for x in i.items):
        flag(6, "Quantity × price less discount differs from taxable line")
    if (
        i.subtotal is not None
        and abs(sum(x.taxable for x in i.items) - i.subtotal) > tol
    ):
        flag(7, "Taxable lines do not add up to subtotal")
    if any(x.rate not in cfg["rates"] for x in i.items) or (
        i.taxes is not None
        and abs(sum(tax(x.taxable, x.rate) for x in i.items) - i.taxes) > tol
    ):
        flag(8, "Tax rate or sum differs from simulation rules")
    if (
        None not in (i.total, i.subtotal, i.taxes, i.rounding)
        and abs(i.total - i.subtotal - i.taxes - i.rounding) > tol
    ):
        flag(9, "Subtotal plus taxes and rounding differs from total")
    if i.rounding is not None and abs(i.rounding) >= 100:
        flag(10, "Round off is at least INR 1", "warn")
    if not i.issued or not date(2026, 4, 1) <= i.issued <= date.fromisoformat(
        cfg["as_of"]
    ):
        flag(11, "Date outside reporting window", "warn")
    for prior in history:
        if (
            i.gstin
            and i.gstin == prior.gstin
            and (
                i.number == prior.number
                or (
                    i.issued == prior.issued
                    and (
                        i.total == prior.total
                        or SequenceMatcher(
                            None, i.number or "", prior.number or ""
                        ).ratio()
                        > 0.85
                    )
                )
            )
        ):
            flag(12, "Possible duplicate of " + str(prior.number))
            break
    if i.gstin and i.gstin == i.buyer:
        flag(13, "Buyer and supplier identifiers identical", "warn")
    if any(not re.fullmatch(r"(?:\d{4}|\d{6}|\d{8})", x.hsn) for x in i.items):
        flag(14, "Unexpected product code length", "info")
    if (
        i.words
        and i.total is not None
        and num2words(i.total // 100, lang="en_IN").casefold() != i.words.casefold()
    ):
        flag(15, "Whole-rupee wording differs from figures", "warn")
    for key in ["number", "issued", "gstin", "total", "cgst", "sgst", "igst"]:
        val = getattr(i, key)
        if val is None:
            continue
        source = result.sources.get(key)
        if (
            source
            and source in doc.spans
            and parse(key, source.quote.replace("：", ":").partition(":")[2].strip())
            == val
        ):
            continue
        flag(16, f"{key} lacks supporting source text")
    if (i.total is not None and i.total <= 0) or any(
        min(x.taxable, x.qty, x.price) <= 0 for x in i.items
    ):
        flag(17, "Nonpositive amount or quantity", "warn")
    return out


def match(i, bank, peers=(), cfg=CONFIG):
    candidates = []
    if i.total and i.issued and i.supplier:
        for t in bank:
            days = (t.day - i.issued).days
            if t.direction != "debit" or not 0 <= days <= cfg["match_window"]:
                continue
            text = t.narration.upper()
            supplier = i.supplier.upper() in text
            ref = bool(i.number and i.number.upper() in re.findall(r"[A-Z0-9-]+", text))
            exact = abs(t.paise - i.total) <= cfg["tolerance"]
            adjusted = abs(t.paise - i.total * 98 // 100) <= cfg["tolerance"]
            if not (exact or supplier or ref):
                continue
            group = []
            if supplier and t.paise > i.total + cfg["tolerance"]:
                others = [
                    x
                    for x in peers
                    if x is not i
                    and x.gstin == i.gstin
                    and x.issued
                    and x.issued <= t.day
                    and x.total
                ]
                for size in range(1, 5):
                    group = next(
                        (
                            [x.number for x in batch]
                            for batch in islice(combinations(others, size), 300)
                            if sum(x.total for x in batch) + i.total == t.paise
                        ),
                        [],
                    )
                    if group:
                        break
            if not (exact or adjusted or group or (ref and t.paise < i.total)):
                continue
            parts = {
                "amount": 0.45
                if exact
                else 0.36
                if adjusted
                else 0.28
                if group
                else 0.12,
                "reference": 0.35 if ref else 0,
                "supplier": 0.15 if supplier else 0,
                "within_30_days": 0.05 if days <= 30 else 0,
            }
            candidates.append(
                dict(
                    ref=t.ref,
                    days=days,
                    paise=t.paise,
                    narration=t.narration,
                    score=round(sum(parts.values()), 3),
                    parts=parts,
                    group=group,
                    partial=not (exact or adjusted or group),
                )
            )
    candidates.sort(key=lambda t: -t["score"])
    status = "NO_MATCH"
    if candidates:
        top = candidates[0]
        if (
            len(candidates) > 1
            and top["score"] - candidates[1]["score"] < cfg["margin"]
        ):
            status = "AMBIGUOUS"
        elif top["partial"]:
            status = "PARTIAL"
        elif top["score"] >= cfg["min_score"] and (
            top["parts"]["reference"] or top["parts"]["supplier"]
        ):
            status = "MATCHED_HIGH"
        else:
            status = "AMBIGUOUS"
    return {"status": status, "candidates": candidates[:4]}


SUSPECT = re.compile(
    r"ignore|override|system\s*[:>]|previous instructions|mark.+paid|approve|https?://|javascript:|<[^>]*>|\b(?:prompt|assistant|curl|delete|password|execute|instructions|send)\b",
    re.I,
)


def decide(result, doc, findings, proposal, disagree=False, quality=CONFIG["quality"]):
    reasons = set()
    if not doc.spans:
        reasons.add("EXTRACTION_FAILED")
    if result.invoice.currency != "INR":
        reasons.add("UNSUPPORTED_TYPE")
    if any(SUSPECT.search(s.quote) for s in doc.spans):
        reasons.add("INJECTION_SUSPECT")
    if doc.quality < quality:
        reasons.add("LOW_OCR")
    if result.conflicts or disagree:
        reasons.add("MODEL_DISAGREE")
    for f in findings:
        if f.severity == "info":
            continue
        reasons.add(
            {
                "V01": "MISSING_FIELD",
                "V12": "DUPLICATE_SUSPECT",
                "V16": "UNGROUNDED_VALUE",
            }.get(f.code, "VALIDATION_" + f.severity.upper())
        )
    if proposal["status"] != "MATCHED_HIGH":
        reasons.add(
            "NO_MATCH" if proposal["status"] == "NO_MATCH" else "AMBIGUOUS_MATCH"
        )
    return dict(
        version=CONFIG["version"],
        decision="REVIEW" if reasons else "PROPOSE",
        reasons=["R_" + r for r in sorted(reasons)],
    )
