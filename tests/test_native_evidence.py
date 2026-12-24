"""Verify saved development outcomes from source pointers. Never start native inference here."""

import json
from pathlib import Path

import pytest

from ledgerlens.decide import decide, match, validate
from ledgerlens.extract import Extraction, ingest
from ledgerlens.microinfer import FIELDS, PROMPT, grounded
from ledgerlens.models import Invoice, Label
from ledgerlens.native_report import comparison
from ledgerlens.synthetic import build, digest

ROOT = Path("reports/microinfer")


@pytest.mark.parametrize("name", ["first", "headers", "additional"])
def test_native_evidence(name, tmp_path):
    saved = json.loads((ROOT / f"{name}.json").read_text())
    expected = json.loads(Path("docs/dev.json").read_text())
    extension = name == "additional"
    clean = build("dev", tmp_path, n=26 if extension else 3)
    ids = [k[:-4] for k in expected if k.endswith(".pdf")]
    selected = ids[3:23] if extension else ids[:3]
    assert len(saved["rows"]) == len(selected)
    assert (
        saved["attempts"]
        == sum(len(r["attempts"]) for r in saved["rows"])
        <= (22 if extension else 4)
    )
    if name != "first":
        assert saved["prompt_sha"] == digest(PROMPT.encode())
    for key, row in zip(selected, saved["rows"], strict=True):
        assert key == row["fixture"]
        file = f"{key}.pdf"
        assert clean[file] == expected[file]
        doc = ingest((tmp_path / "dev" / file).read_bytes())
        truth = Label.model_validate_json((tmp_path / "dev" / f"{key}.json").read_bytes()).invoice
        attempts = row["attempts"]
        assert len(attempts) <= 2
        if not attempts:
            assert row["status"] in {"deadline", "quota", "no_headers"}
        if len(attempts) == 2:
            assert attempts[0]["status"] in {"timeout", "busy"}
        assert all(a["duration_ms"] >= 0 for a in attempts)
        if attempts and row["status"] not in {"deadline", "quota"}:
            assert row["status"] == attempts[-1]["status"]
        indices = row.get("source_indices", {})
        if row["status"] == "grounded":
            assert set(indices) == set(FIELDS)
            assert all(type(v) is int and 0 <= v < len(doc.spans) for v in indices.values())
            fields = {k: doc.spans[v].quote.partition(":")[2].strip() for k, v in indices.items()}
            result = grounded(doc, json.dumps(fields))
            assert result.sources == {k: doc.spans[v] for k, v in indices.items()}
            assert 0 < attempts[-1]["generated_tokens"] < saved["token_cap"]
        else:
            assert not indices
            result = Extraction(
                invoice=Invoice(), sources={}, conflicts=[row["status"]], backend="microinfer"
            )
        assert row["correct"] == {
            k: getattr(result.invoice, k) == getattr(truth, k) for k in FIELDS
        }
        assert result.invoice.total is None
        policy = decide(result, doc, validate(result, doc), match(result.invoice, [], []))
        assert policy["decision"] == row["decision"] == "REVIEW"
        assert policy["reasons"] == row["reasons"]


def test_native_report_rebuilds_from_development_data(tmp_path):
    saved = json.loads((ROOT / "additional.json").read_text())
    assert comparison(saved, tmp_path) == (ROOT / "report.md").read_text()
