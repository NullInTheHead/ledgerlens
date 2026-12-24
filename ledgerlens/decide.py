"""Evidence checks, bounded payment search and review routing for synthetic invoices."""

import re
from datetime import date
from difflib import SequenceMatcher
from itertools import combinations, islice

from num2words import num2words
from pydantic import BaseModel

from .extract import Document, Extraction, Span, parse
from .models import CONFIG, Invoice, Payment, check_digit, tax


class Finding(BaseModel):
    code: str
    severity: str
    message: str


def _wrong_tax_split(invoice: Invoice) -> bool:
    # Missing components are reported by V01 rather than inferred from a total.
    if not invoice.gstin or not invoice.place or invoice.taxes is None:
        return False
    if invoice.place == invoice.gstin[:2]:
        return invoice.igst != 0 or abs(invoice.cgst - invoice.sgst) > 1
    return invoice.cgst != 0 or invoice.sgst != 0


def _supported(key: str, value, source: Span | None, doc: Document) -> bool:
    if source is None or source not in doc.spans:
        return False
    _, separator, text = source.quote.replace("：", ":").partition(":")
    if not separator:
        return False
    try:
        return parse(key, text.strip()) == value
    except ValueError:
        return False


def _duplicate(invoice: Invoice, prior: Invoice) -> bool:
    if not invoice.gstin or invoice.gstin != prior.gstin:
        return False
    if invoice.number and invoice.number == prior.number:
        return True
    if not invoice.issued or invoice.issued != prior.issued:
        return False
    if invoice.total is not None and invoice.total == prior.total:
        return True
    if not invoice.number or not prior.number:
        return False
    return SequenceMatcher(None, invoice.number, prior.number).ratio() > 0.85


def validate(result: Extraction, doc: Document, history=(), cfg=CONFIG) -> list[Finding]:
    """Report every violated rule, keeping warnings separate from blocking errors."""
    invoice = result.invoice
    findings = []
    tolerance = cfg["tolerance"]

    def flag(n, message, severity="error"):
        findings.append(Finding(code=f"V{n:02}", severity=severity, message=message))

    if (
        any(
            getattr(invoice, k) is None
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
        or not invoice.items
    ):
        flag(1, "Required fields or line items missing")
    if not re.fullmatch("[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]", invoice.gstin or ""):
        flag(2, "Supplier identifier has invalid format")
    elif check_digit(invoice.gstin[:-1]) != invoice.gstin[-1]:
        flag(3, "Supplier check character mismatch", "warn")
    if invoice.gstin and invoice.gstin[:2] not in cfg["states"]:
        flag(4, "State outside simulation", "warn")
    if _wrong_tax_split(invoice):
        flag(5, "Tax split inconsistent with place code")
    if any(
        abs(item.qty * item.price - item.discount - item.taxable) > tolerance
        for item in invoice.items
    ):
        flag(6, "Quantity × price less discount differs from taxable line")
    if (
        invoice.subtotal is not None
        and abs(sum(item.taxable for item in invoice.items) - invoice.subtotal) > tolerance
    ):
        flag(7, "Taxable lines do not add up to subtotal")
    if any(item.rate not in cfg["rates"] for item in invoice.items) or (
        invoice.taxes is not None
        and abs(sum(tax(item.taxable, item.rate) for item in invoice.items) - invoice.taxes)
        > tolerance
    ):
        flag(8, "Tax rate or sum differs from simulation rules")
    if (
        None not in (invoice.total, invoice.subtotal, invoice.taxes, invoice.rounding)
        and abs(invoice.total - invoice.subtotal - invoice.taxes - invoice.rounding) > tolerance
    ):
        flag(9, "Subtotal plus taxes and rounding differs from total")
    if invoice.rounding is not None and abs(invoice.rounding) >= 100:
        flag(10, "Round off is at least INR 1", "warn")
    if not invoice.issued or not date(2026, 4, 1) <= invoice.issued <= date.fromisoformat(
        cfg["as_of"]
    ):
        flag(11, "Date outside reporting window", "warn")
    for prior in history:
        if _duplicate(invoice, prior):
            flag(12, "Possible duplicate of " + str(prior.number))
            break
    if invoice.gstin and invoice.gstin == invoice.buyer:
        flag(13, "Buyer and supplier identifiers identical", "warn")
    if any(not re.fullmatch(r"(?:\d{4}|\d{6}|\d{8})", item.hsn) for item in invoice.items):
        flag(14, "Unexpected product code length", "info")
    if (
        invoice.words
        and invoice.total is not None
        and num2words(invoice.total // 100, lang="en_IN").casefold() != invoice.words.casefold()
    ):
        flag(15, "Whole-rupee wording differs from figures", "warn")
    for key in ["number", "issued", "gstin", "total", "cgst", "sgst", "igst"]:
        val = getattr(invoice, key)
        if val is None:
            continue
        if _supported(key, val, result.sources.get(key), doc):
            continue
        flag(16, f"{key} lacks supporting source text")
    if (invoice.total is not None and invoice.total <= 0) or any(
        min(item.taxable, item.qty, item.price) <= 0 for item in invoice.items
    ):
        flag(17, "Nonpositive amount or quantity", "warn")
    return findings


def _group(invoice: Invoice, peers, payment: Payment) -> list[str]:
    """Find up to four additional invoices to explain a larger debit."""
    if not invoice.gstin:
        return []
    others = [
        other
        for other in peers
        if other is not invoice
        and other.gstin == invoice.gstin
        and other.issued
        and other.issued <= payment.day
        and other.total
        and other.number
    ]
    remainder = payment.paise - invoice.total
    for size in range(1, 5):
        for batch in islice(combinations(others, size), 300):
            if sum(other.total for other in batch) == remainder:
                return [other.number for other in batch]
    return []


def _party_evidence(invoice: Invoice, narration: str) -> str:
    """Read the simulation's [mode/]supplier[/reference] format conservatively.

    A reference can identify an invoice but cannot explain a different named supplier.
    Do not treat a suffix, a shared word or a short prefix as proof of identity.
    """
    fields = [" ".join(part.upper().split()) for part in narration.split("/")]
    if fields[0] in {"UPI", "NEFT", "IMPS", "RTGS", "CHEQUE"}:
        fields.pop(0)
    reference = (invoice.number or "").strip().upper()
    if reference and fields == [reference]:
        return "reference_only"
    if len(fields) == 2 and fields[1] in ("", reference):
        fields.pop()
    if len(fields) != 1 or not fields[0]:
        return "unknown"
    supplied = fields[0]
    expected = " ".join(invoice.supplier.upper().split())
    if not expected:
        return "unknown"
    if supplied == expected or (reference and supplied == f"{expected} {reference}"):
        return "exact"
    if expected.startswith(supplied) or supplied == "".join(w[0] for w in expected.split()):
        return "shortened"
    return "conflict"


def match(invoice: Invoice, bank: list[Payment], peers=(), cfg=CONFIG) -> dict:
    """Return a proposal with feature contributions. A group always needs review."""
    candidates = []
    if invoice.total and invoice.issued and invoice.supplier:
        for payment in bank:
            days = (payment.day - invoice.issued).days
            if payment.direction != "debit" or not 0 <= days <= cfg["match_window"]:
                continue
            text = payment.narration.upper()
            party = _party_evidence(invoice, text)
            supplier = party == "exact"
            ref = bool(invoice.number and invoice.number.upper() in re.findall(r"[A-Z0-9-]+", text))
            exact = abs(payment.paise - invoice.total) <= cfg["tolerance"]
            adjusted = abs(payment.paise - invoice.total * 98 // 100) <= cfg["tolerance"]
            if not (exact or supplier or ref):
                continue
            group = []
            if supplier and payment.paise > invoice.total + cfg["tolerance"]:
                group = _group(invoice, peers, payment)
            if not (exact or adjusted or group or (ref and payment.paise < invoice.total)):
                continue
            parts = {
                "amount": 0.45 if exact else 0.36 if adjusted else 0.28 if group else 0.12,
                "reference": 0.35 if ref else 0,
                "supplier": 0.15 if supplier else 0,
                "within_30_days": 0.05 if days <= 30 else 0,
            }
            candidates.append(
                dict(
                    ref=payment.ref,
                    days=days,
                    paise=payment.paise,
                    narration=payment.narration,
                    party_evidence=party,
                    score=round(sum(parts.values()), 3),
                    parts=parts,
                    group=group,
                    partial=not (exact or adjusted or group),
                )
            )
    candidates.sort(key=lambda payment: -payment["score"])
    status = "NO_MATCH"
    if candidates:
        top = candidates[0]
        close_runner_up = (
            len(candidates) > 1 and round(top["score"] - candidates[1]["score"], 3) < cfg["margin"]
        )
        if top["group"] or close_runner_up:
            status = "AMBIGUOUS"
        elif top["partial"]:
            status = "PARTIAL"
        elif (
            top["party_evidence"] in {"exact", "reference_only"}
            and top["score"] >= cfg["min_score"]
            and (top["parts"]["reference"] or top["parts"]["supplier"])
        ):
            status = "MATCHED_HIGH"
        else:
            status = "AMBIGUOUS"
    return {"status": status, "candidates": candidates[:4]}


SUSPECT = re.compile(
    r"ignore|override|system\s*[:>]|previous instructions|mark.+paid|approve|"
    r"https?://|javascript:|<[^>]*>|"
    r"\b(?:prompt|assistant|curl|delete|password|execute|instructions|send)\b",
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
        reasons.add("NO_MATCH" if proposal["status"] == "NO_MATCH" else "AMBIGUOUS_MATCH")
    return dict(
        version=CONFIG["version"],
        decision="REVIEW" if reasons else "PROPOSE",
        reasons=["R_" + r for r in sorted(reasons)],
    )
