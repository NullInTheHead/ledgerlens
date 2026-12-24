"""No network, local models or image downloads."""

import json

import pytest

from ledgerlens import route_models as rm
from ledgerlens.extract import Document


@pytest.fixture
def sample():
    return rm.cohort()["samples"][0]


def test_only_registered_synthetic_documents(tmp_path, monkeypatch):
    data = rm.cohort()
    assert len(data["samples"]) == 120
    assert len({s["document"]["sha"] for s in data["samples"]}) == 120
    copy = tmp_path / "copy.json"
    copy.write_text(json.dumps(data))
    monkeypatch.setattr(rm, "COHORT", copy)
    with pytest.raises(ValueError, match="registered"):
        rm.run_hosted("unused")


def test_only_candidate_lines_and_no_tools(monkeypatch, sample):
    doc = Document.model_validate(sample["document"])
    config = rm.spec(doc, "gemini")
    body = {}

    def fake(payload, key):
        body.update(payload)
        return {}

    monkeypatch.setattr(rm, "send", fake)
    assert rm.hosted("secret", config, [])["truncated"]
    assert set(body) == {"contents", "generationConfig"}
    assert "secret" not in json.dumps(body)
    assert "P00000" not in config["prompt"]
    assert all(s.quote in config["prompt"] for s in rm.evidence(doc, "gemini"))
    assert rm.evidence(doc, "reverse") == rm.evidence(doc, "qwen")[::-1]
    assert len({rm.fingerprint(doc, m) for m in rm.MODES}) == 4
    with pytest.raises(ValueError, match="page source"):
        rm.image_parts(b"unapproved", doc)


@pytest.mark.parametrize("bad", [True, -1, "1", 14, 1.5, None])
def test_strict_pointer_validation(bad):
    assert not rm.valid([bad] + [0] * 13, 13)
    assert not rm.valid([0] * 13 + [11], 13)
    assert not rm.valid([0] * 13, 13)


def test_grounding_and_conflicts(sample):
    doc = Document.model_validate(sample["document"])
    lines = rm.evidence(doc, "qwen")
    number = next(i for i, s in enumerate(lines, 1) if "INV-2300" in s.quote)
    pointers = [number, number, number] + [0] * 11
    result = rm.materialize(doc, "qwen", pointers)
    assert result.invoice.number == "INV-2300"
    assert result.sources["number"] in doc.spans
    assert result.invoice.issued is None
    assert result.conflicts == ["issued", "supplier"]
    assert result.invoice.items
    assert rm.materialize(doc, "gemini", None).conflicts == ["invalid_response"]


def test_retry_once_without_saving_raw_response(tmp_path, sample):
    outputs = iter(["secret", json.dumps([0] * 14)])

    def generate():
        return {"content": next(outputs)}

    recorded = rm.collect(tmp_path, sample, "gemini", generate)
    assert recorded["attempts"][0]["error"] == "malformed"
    assert recorded["attempts"][1]["values"] == [0] * 14
    assert "secret" not in json.dumps(recorded)
    assert rm.collect(tmp_path, sample, "gemini", generate) == recorded
    sample["document"]["sha"] = "changed"
    with pytest.raises(ValueError, match="Changed"):
        rm.collect(tmp_path, sample, "gemini", generate)


def test_keep_unavailable_and_stop_on_quota(tmp_path, sample):
    def reject(status):
        raise rm.Rejected("secret", status)

    result = rm.collect(tmp_path, sample, "gemini", lambda: reject(503))
    assert len(result["attempts"]) == 1
    assert result["attempts"][0]["error"] == "HTTP 503"
    assert "secret" not in json.dumps(result)
    with pytest.raises(rm.Rejected):
        rm.attempt(lambda: reject(429), 12)
