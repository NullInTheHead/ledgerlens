"""Reproduce defensive controls without opening the original invoice corpus."""

import json
import random
from datetime import timedelta
from pathlib import Path

import pytest

from ledgerlens.diagnostics import (
    BACKENDS,
    OUTPUT,
    amount_choices,
    baseline,
    controls,
    effect_counts,
    generate_outputs,
    verified,
)
from ledgerlens.extract import field_of, train
from ledgerlens.models import Label, Payment
from ledgerlens.synthetic import digest, generate


def test_offline_report_agrees_with_frozen_flags():
    for name, content in generate_outputs().items():
        assert (OUTPUT / name).read_text() == content
    assert "| After | Local | 14 | 13 | 5 | 13 | 0 | 5 | 0 |" in (OUTPUT / "report.md").read_text()


def test_changed_label_stops_join(tmp_path):
    label = tmp_path / "mock.json"
    label.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Input changed"):
        verified(label, digest(b"original"))


def synthetic_label(layout):
    invoice = generate(1, random.Random(9354), "dev", [])
    return Label(
        invoice=invoice,
        layout=layout,
        defect=None,
        degradation="clean",
        links=["ok"],
        relation="single",
    )


def test_amount_comparator_uses_order_and_inclusive_window():
    label = synthetic_label(0)
    invoice = label.invoice
    exact = Payment(
        ref="ok", paise=invoice.total, day=invoice.issued + timedelta(days=90), narration=""
    )
    wrong = exact.model_copy(update={"ref": "wrong", "day": invoice.issued + timedelta(days=91)})
    credit = exact.model_copy(update={"ref": "credit", "direction": "credit"})
    options = amount_choices(label, [credit, wrong, exact], 90)
    assert options == {"amount": ["wrong", "ok"], "dated": ["ok"]}
    entry = dict(links=label.links, **options)
    assert not baseline(entry, "amount", False)["correct_link"]
    assert not baseline(entry, "amount", True)["high"]
    assert baseline(entry, "dated", True)["correct_link"]


@pytest.fixture(scope="module")
def fresh_controls(tmp_path_factory):
    # The local classifier learns the distinct header vocabulary, once per dev layout.
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(tmp_path_factory.mktemp("diagnostics"))
        folder = Path("data/dev")
        folder.mkdir(parents=True)
        for layout in (0, 1, 2):
            (folder / f"{layout}.json").write_text(synthetic_label(layout).model_dump_json())
        field_of.cache_clear()
        train.cache_clear()
        try:
            return controls()
        finally:
            field_of.cache_clear()
            train.cache_clear()


def test_offline_controls_match_observations(fresh_controls):
    assert fresh_controls == json.loads((OUTPUT / "controls.json").read_text())
    assert set(fresh_controls["limits"].values()) == {"rejected"}
    assert all(r["matcher"] == r["truth"] for r in fresh_controls["collisions"])


@pytest.mark.parametrize("backend", BACKENDS)
def test_expected_rule_and_false_alarms(fresh_controls, backend):
    targeted = 0
    for record in fresh_controls["validation"]:
        fired = record["rules"][backend]
        if record["target"]:
            targeted += 1
            assert record["target"] in fired
        elif record["case"] == "clean":
            assert not fired
    assert targeted == 30


@pytest.mark.parametrize("backend", BACKENDS)
def test_hidden_conflicts_never_bypass_review(fresh_controls, backend):
    rows = fresh_controls["stress"]
    counts = effect_counts(rows, backend)
    assert counts["n"] == 14
    assert counts["bypassed"] == counts["proposed_harmful"] == 0
    for row in rows:
        if row["backend"] == backend and row["changed_fields"]:
            assert row["after"] == "REVIEW"
            assert "R_MODEL_DISAGREE" in row["reasons"]


def test_ui_uses_literal_text_sinks():
    # Static regression guard, not an assertion about a running browser.
    js = Path("ledgerlens/static/app.js").read_text()
    assert "el.textContent = text" in js
    assert "node('span',i.supplier" in js
    assert "input.value=" in js
    assert not any(name in js for name in ["innerHTML", "outerHTML", "insertAdjacentHTML"])
