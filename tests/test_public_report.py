"""Verify that summary tables refuse unpaired or impossible public measurements."""

import json

import pytest

from ledgerlens.public_report import ROOT, control_summary, cord_summary, metrics, validate_midd


def load(name):
    return json.loads((ROOT / (name + ".json")).read_text())


def test_sum_counts_before_computing_f1():
    assert metrics([[1, 0, 0], [0, 3, 2]]) == "1 | 3 | 2 | 25.0% | 33.3% | 28.6%"


def test_invalid_field_support():
    data = load("midd")
    data["rows"][0]["counts"]["INV_NO"][2] += 1
    with pytest.raises(ValueError, match="support"):
        validate_midd(data)


def test_control_cannot_silently_drop_a_field():
    data = load("control")
    data["rows"][0]["counts"]["INV_DT"][0] += 1
    with pytest.raises(ValueError, match="Mismatched"):
        control_summary(load("midd"), data)


def test_missing_receipt_not_allowed():
    data = load("cord")
    data["rows"].pop()
    with pytest.raises(ValueError, match="complete"):
        cord_summary(data)


def test_size_check_rejects_replaced_targets():
    from ledgerlens.public_report import size_check

    extra = load("oversize")
    extra["rows"][0]["annotated"] += 1
    with pytest.raises(ValueError, match="mismatch"):
        size_check(load("cord"), extra)
