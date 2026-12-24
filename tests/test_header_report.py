"""Replay checks run entirely on generated positions, with no inference or credentials."""

import json

import pytest

from ledgerlens.gemini import MODEL_ID, Gemini
from ledgerlens.gemini_report import first_pass
from ledgerlens.header_report import NAMES, paired, report
from ledgerlens.llm_challenge import GEMMA, QWEN, challenge, fingerprint


def batch(model):
    items = challenge(extension=True)
    return {
        "fingerprint": fingerprint(items, model),
        "rows": [
            {
                "id": item.key,
                "raw": json.dumps(item.truth),
                "error": None,
                "version": MODEL_ID,
                "finish": "STOP",
                "seconds": 0.5,
                "output_tokens": 50,
                "prompt_tokens": 160,
            }
            for item in items
        ],
        "rejections": [],
    }


def test_service_failure_is_distinct_from_unattempted_case():
    data = batch(Gemini)
    removed = data["rows"].pop()
    with pytest.raises(ValueError, match="one outcome"):
        first_pass(data, extension=True)
    data["rejections"].append({"id": removed["id"], "status": 429})
    with pytest.raises(ValueError, match="HTTP"):
        first_pass(data, extension=True)
    data["rejections"][0]["status"] = 503
    last = first_pass(data, extension=True)[-1][1]["gemini"]
    assert len(last["errors"]) == 6
    assert last["review"] == ["invalid_output"]


def test_truncation_never_becomes_a_proposal():
    data = batch(Gemini)
    data["rows"][0]["finish"] = "MAX_TOKENS"
    with pytest.raises(ValueError, match="Incomplete"):
        first_pass(data, extension=True)
    data["rows"][0]["raw"] = ""
    assert first_pass(data, extension=True)[0][1]["gemini"]["review"] == ["invalid_output"]


def test_fallback_preserves_valid_local_decisions_and_keeps_original_failure():
    data = {"gemini": batch(Gemini), "gemma": batch(GEMMA), "qwen": batch(QWEN)}
    data["gemini"]["rows"][0]["raw"] = "{}"
    routes = paired(data)
    assert all(len(rows) == 100 for rows in routes.values())
    model = routes[NAMES["gemini"]]
    assert len(model[19]["errors"]) == len(model[20]["errors"]) == 6
    for primary in ("Exact labels", NAMES["gemma"], NAMES["qwen"]):
        fallback = routes[f"{primary} then Gemini"]
        assert fallback[20] == routes[primary][20]
        assert not fallback[20]["review"]
        assert fallback[23]["review"] == ["missing"]
    text = report(data)
    assert "S20 (HTTP 503)" in text
    assert "| Gemini 3.5 Flash-Lite | 474/480 |" in text
    assert "| Gemini 3.5 Flash-Lite | 588/600 |" in text
    assert "| Exact labels | 60/100 | 20 |" in text


def test_models_cannot_exchange_checkpoints():
    with pytest.raises(ValueError, match="configuration"):
        paired({"gemma": batch(QWEN)})
    with pytest.raises(ValueError, match="at least one"):
        paired({})
