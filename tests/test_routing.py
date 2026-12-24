"""Exercise both stages with mock readings and development examples only."""

import json
from pathlib import Path
from xml.etree import ElementTree

import pytest

from ledgerlens import route_eval as re
from ledgerlens import route_models as rm
from ledgerlens import routing
from ledgerlens.extract import Document, extract


def reading(sample, mode, *, fail=False):
    doc = Document.model_validate(sample["document"])
    sources = extract(doc, "rules").sources
    spans = rm.evidence(doc, mode)
    pointers = [spans.index(sources[k]) + 1 if k in sources else 0 for k in rm.FIELDS]
    attempt = dict(values=pointers + [9], seconds=0.5, tokens_evaluated=200, tokens_predicted=35)
    if fail:
        attempt.update(values=None, error="HTTP 503")
    return dict(
        id=sample["id"], mode=mode, fingerprint=rm.fingerprint(doc, mode), attempts=[attempt]
    )


def setup_cases():
    data = rm.cohort()
    data["samples"] = data["samples"][:4]
    readings = {
        sample["id"]: {mode: reading(sample, mode) for mode in rm.MODES}
        for sample in data["samples"]
    }
    return data, readings


def test_escalation_is_policy_specific():
    data, readings = setup_cases()
    readings["dev-000"]["reverse"]["attempts"][0]["values"][0] = 0
    cases, bank = re.prepare(data, "dev", readings)
    assert re.evaluate(cases, bank, "R3")[0]["hosted"] == 0
    assert re.evaluate(cases, bank, "R4")[0]["hosted"] == 0
    assert re.evaluate(cases, bank, "R5")[0]["route"] == ["qwen", "reverse", "gemini"]
    assert re.evaluate(cases, bank, "R6", {"review_only": True})[0]["route"] == ["review"]
    assert re.evaluate(cases, bank, "R2")[0]["tokens"] == 235


def test_missing_prediction_does_not_disappear():
    data, readings = setup_cases()
    for mode in ("gemini", "qwen"):
        readings["dev-000"][mode] = reading(data["samples"][0], mode, fail=True)
    cases, bank = re.prepare(data, "dev", readings)
    result = re.evaluate(cases, bank, "R4")[0]
    assert result["hosted"] == 1
    assert not result["accepted"]
    assert "R_MODEL_DISAGREE" in result["reasons"]
    assert result["route"] == ["qwen", "gemini"]


def test_fingerprint_and_attempt_chain():
    data, readings = setup_cases()
    row = readings["dev-000"]["gemini"]
    row["attempts"] *= 2
    with pytest.raises(ValueError, match="retry"):
        re.prepare(data, "dev", readings)
    row["fingerprint"] = "changed"
    with pytest.raises(ValueError, match="Mismatched"):
        re.prepare(data, "dev", readings)


def test_frozen_replay_in_sandbox(tmp_path, monkeypatch):
    data, readings = setup_cases()
    # Duplicate four development fixtures to test orchestration without using test labels.
    data["banks"]["test"] = data["banks"]["dev"]
    for row in list(data["samples"]):
        name = row["id"].replace("dev", "test")
        data["samples"].append(row | {"id": name})
        readings[name] = {
            mode: record | {"id": name} for mode, record in readings[row["id"]].items()
        }
    monkeypatch.setattr(routing, "ROOT", tmp_path)
    monkeypatch.setattr(routing, "FREEZE", tmp_path / "freeze.json")
    monkeypatch.setattr(routing, "MANIFEST", tmp_path / "run.json")
    monkeypatch.setattr(routing, "cohort", lambda: data)
    monkeypatch.setattr(routing, "collect_readings", lambda data, split: readings)
    monkeypatch.setattr(routing, "version", lambda: "test")
    (tmp_path / "protocol.md").write_text("unit test")
    routing.freeze_dev()
    routing.check()
    routing.score_test()
    routing.check()
    with pytest.raises(FileExistsError):
        routing.score_test()
    assert json.loads(routing.MANIFEST.read_text())["evaluations"] == 1
    results = json.loads((tmp_path / "test.json").read_text())["results"]
    assert results["R0"]["aer"] is None
    assert results["R2"]["paired"]["R2"]["coverage"]["interval"] == [0, 0]
    assert results["R2"]["requests"] == 4
    assert results["R3"]["requests"] == 0
    assert ElementTree.parse(tmp_path / "routing.svg").getroot().tag.endswith("svg")
    (tmp_path / "report.md").write_text("changed")
    with pytest.raises(ValueError, match="Stale"):
        routing.check()
    (tmp_path / "protocol.md").write_text("changed")
    with pytest.raises(ValueError, match="changed"):
        routing.frozen()
    assert Path("reports/routing/protocol.md").is_file()
