"""Counterparty agreement takes priority over a large numerical match score."""

from datetime import date

import pytest

from ledgerlens.decide import match
from ledgerlens.models import Invoice, Payment


def proposal(narration):
    invoice = Invoice(
        supplier="Banyan Paper", number="INV-4805", issued=date(2026, 7, 10), total=110_000
    )
    debit = Payment(ref="demo", day=invoice.issued, paise=invoice.total, narration=narration)
    return match(invoice, [debit])


@pytest.mark.parametrize(
    "narration, evidence",
    [
        ("Other supplier / INV-4805", "conflict"),
        ("NEFT/Other supplier/INV-4805", "conflict"),
        ("IMPS/Other Banyan Paper/INV-4805", "conflict"),
        ("UPI/Banyan Paper Plus/INV-4805", "conflict"),
        ("RTGS/Banyan/INV-4805", "shortened"),
        ("CHEQUE/BP/INV-4805", "shortened"),
        ("NEFT/Other supplier/Banyan Paper/INV-4805", "unknown"),
        ("UPI//INV-4805", "unknown"),
    ],
)
def test_named_supplier_must_agree(narration, evidence):
    result = proposal(narration)
    candidate = result["candidates"][0]
    assert candidate["score"] >= 0.8
    assert candidate["party_evidence"] == evidence
    assert result["status"] == "AMBIGUOUS"


@pytest.mark.parametrize(
    "narration",
    ["UPI/  banyan   paper /Inv-4805", "Banyan Paper/INV-4805", "BANYAN PAPER INV-4805"],
)
def test_party_and_reference_can_agree(narration):
    result = proposal(narration)
    assert result["status"] == "MATCHED_HIGH"
    assert result["candidates"][0]["party_evidence"] == "exact"


def test_bare_reference_is_distinct_from_a_named_conflict():
    assert proposal("INV-4805")["candidates"][0]["party_evidence"] == "reference_only"
    assert proposal("NEFT/INV-4805")["status"] == "MATCHED_HIGH"
    assert proposal("NEFT/INV-48050")["status"] == "AMBIGUOUS"
