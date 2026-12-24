"""Test the synthetic-only adapter without network credentials."""

import json

import pytest

from ledgerlens import gemini
from ledgerlens.llm_challenge import SCHEMA, fixture
from ledgerlens.llm_report import score


def response(item, finish="STOP"):
    return {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {"thought": True, "text": "ignored"},
                        {"text": json.dumps(item.truth)},
                    ]
                },
                "finishReason": finish,
            }
        ],
        "usageMetadata": {"promptTokenCount": 160, "candidatesTokenCount": 36},
        "modelVersion": gemini.MODEL_ID,
    }


def test_same_task_no_answers_no_tools():
    item = fixture(1)
    body = gemini.payload(item)
    assert set(body) == {"contents", "generationConfig"}
    assert body["generationConfig"]["responseJsonSchema"] == SCHEMA
    assert body["generationConfig"]["maxOutputTokens"] == 80
    text = body["contents"][0]["parts"][0]["text"]
    assert text in item.prompt()
    assert all(line in text for line in item.lines)
    assert json.dumps(item.truth) not in text


def test_resume_does_not_repeat_generations(tmp_path, monkeypatch):
    seen = []

    def mock(item, key):
        seen.append(item.key)
        if len(seen) == 2:
            raise gemini.Rejected("rate limited")
        return response(item)

    monkeypatch.setattr(gemini, "request", mock)
    monkeypatch.setattr(gemini.time, "sleep", lambda _: None)
    with pytest.raises(gemini.Rejected):
        gemini.run("fake-secret", tmp_path)
    out = gemini.run("fake-secret", tmp_path)
    gemini.run("fake-secret", tmp_path)
    assert seen == ["S01", "S02"] + [fixture(i).key for i in range(1, 20)]
    assert "fake-secret" not in out.read_text()
    results = score(json.loads(out.read_text()), gemini.Gemini)
    assert all(not row["gemini"]["errors"] for _, row in results)


def test_incomplete_response_is_not_a_prediction(monkeypatch):
    monkeypatch.setattr(gemini, "request", lambda item, key: response(item, "MAX_TOKENS"))
    row = gemini.record(fixture(1), "test")
    assert row["raw"] == ""
    assert row["finish"] == "MAX_TOKENS"


def test_first_attempt_counts_an_unanswered_request_as_review():
    from ledgerlens.gemini_report import RESULTS, first_pass

    saved = json.loads((RESULTS / "first-pass.json").read_text())
    answers = first_pass(saved)
    assert len(answers) == 20
    assert len(answers[-1][1]["gemini"]["errors"]) == 6
    assert answers[-1][1]["gemini"]["review"] == ["invalid_output"]
    saved["rejections"][0]["id"] = "S01"
    with pytest.raises(ValueError, match="one outcome"):
        first_pass(saved)


def test_follow_up_preserves_service_failures_and_stops_for_quota(tmp_path, monkeypatch):
    seen = []

    def mock(item, key):
        seen.append(item.key)
        if item.key == "S21":
            raise gemini.Rejected("unavailable", 503)
        if len(seen) == 3:
            raise gemini.Rejected("quota", 429)
        return response(item)

    monkeypatch.setattr(gemini, "request", mock)
    monkeypatch.setattr(gemini.time, "sleep", lambda _: None)
    with pytest.raises(gemini.Rejected, match="quota"):
        gemini.run("test", tmp_path, extension=True)
    assert seen == ["S21", "S22", "S23"]
    out = gemini.run("test", tmp_path, extension=True)
    saved = json.loads(out.read_text())
    assert seen[3:] == [fixture(i).key for i in range(22, 100)]
    assert len(saved["rows"]) == 79
    assert saved["rejections"] == [{"id": "S21", "status": 503}]
    assert not (out.parent / "S20.json").exists()


def test_persistent_service_outage_pauses_new_cases(tmp_path, monkeypatch):
    def unavailable(item, key):
        raise gemini.Rejected("unavailable", 503)

    monkeypatch.setattr(gemini, "request", unavailable)
    monkeypatch.setattr(gemini.time, "sleep", lambda _: None)
    with pytest.raises(gemini.Rejected, match="consecutive"):
        gemini.run("test", tmp_path, extension=True)
    assert len(list(tmp_path.glob("*/S*.json"))) == 3
