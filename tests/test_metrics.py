import numpy as np
import pytest

from ledgerlens.pipeline import dataset
from ledgerlens.evaluate import ratios, summarize


def test_frozen_guard():
    with pytest.raises(ValueError):
        dataset("test")


@pytest.mark.parametrize(
    "accepted,unsafe", [(False, False), (True, False), (True, True)]
)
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
