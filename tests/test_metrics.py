import numpy as np
import pytest

from ledgerlens.evaluate import ratios, summarize
from ledgerlens.pipeline import dataset


def test_frozen_guard():
    with pytest.raises(ValueError):
        dataset("test")


@pytest.mark.parametrize("accepted,unsafe", [(False, False), (True, False), (True, True)])
def test_rates(accepted, unsafe):
    row = dict(
        accepted=accepted,
        unsafe=unsafe,
        fields=[],
        high=False,
        correct_link=False,
        linked=False,
        defect=None,
        flagged=False,
        mode="PDF",
        seconds=0.001,
    )
    rows = [row] * 40
    samples = ratios(rows, np.random.default_rng(42).integers(0, 40, (100, 40)))
    m = summarize(rows, samples)
    assert m["aer"] == (float(unsafe) if accepted else None)
    if accepted and not unsafe:
        assert m["upper_three"] == pytest.approx(0.075)


def test_report_guard_detects_inconsistent_rows():
    from ledgerlens.check_reports import check_rows

    names = ["first.pdf", "second.pdf"]
    rows = [
        dict(
            name=name,
            accepted=True,
            fields=[],
            defect=None,
            unsafe=False,
            reasons=[],
            correct_link=False,
        )
        for name in names
    ]
    check_rows(rows, names)
    with pytest.raises(ValueError, match="order"):
        check_rows(rows[::-1], names)
    rows[0]["fields"] = ["total"]
    with pytest.raises(ValueError, match="unsafe"):
        check_rows(rows, names)


def test_empty_acceptance_bootstrap_resamples_are_excluded():
    rows = [dict(accepted=True, unsafe=True), dict(accepted=False, unsafe=False)]
    _, errors, _ = ratios(rows, np.array([[0, 0], [0, 1], [1, 1]]))
    np.testing.assert_equal(errors, [1, 1, np.nan])
