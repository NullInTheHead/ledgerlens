import random
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from ledgerlens import web
from ledgerlens.pipeline import analyze
from ledgerlens.synthetic import build, generate, render


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "DB", tmp_path / "test.sqlite")
    monkeypatch.setattr(web, "dataset", lambda split: ([], []))
    monkeypatch.chdir(tmp_path)
    build("dev", n=3)
    web.seed()
    path = tmp_path / "demo.pdf"
    path.write_bytes(render(generate(0, random.Random(42), "dev", []), 0))
    case = analyze([path], [])[0]
    with web.db() as con:
        web.store(con, case)
    with TestClient(web.app) as client:
        yield client


def test_review(api):
    assert api.get("/queue").json()[0]["decision"] == "REVIEW"
    assert api.get("/image/1/0").content.startswith(b"\x89PNG")
    action = {
        "actor": "Demo",
        "action": "Approved",
        "opened": (datetime.now(timezone.utc) - timedelta(seconds=8)).isoformat(),
        "edits": {"total": "42000"},
    }
    assert api.post("/review/1", json=action).status_code == 200
    assert api.post("/review/1", json=action).status_code == 409
    assert "42000" in api.get("/audit/1").json()[-1]["payload"]
    with web.db() as con, pytest.raises(sqlite3.IntegrityError):
        con.execute("DELETE FROM audit")


def test_origin_and_type(api):
    assert api.post("/upload", files={"file": ("test.txt", b"hello")}).status_code == 415
    assert api.post("/upload", headers={"origin": "https://example.com"}).status_code == 403


def test_document_change_is_detected(api):
    from pathlib import Path

    Path("demo.pdf").write_bytes(b"different data")
    assert api.get("/image/1/0").status_code == 409
    assert api.get("/image/1/8").status_code == 404


@pytest.mark.parametrize("edits", [{"items": "[]"}, {"issued": "2026-13-01"}, {"total": "10.05"}])
def test_malformed_corrections_do_not_append_a_review(api, edits):
    action = dict(
        actor="Reviewer",
        action="Approved",
        opened=datetime.now(timezone.utc).isoformat(),
        edits=edits,
    )
    assert api.post("/review/1", json=action).status_code == 422
    assert len(api.get("/audit/1").json()) == 1


def test_corrupt_pdf_does_not_enter_queue(api):
    from pathlib import Path

    assert api.post("/upload", files={"file": ("corrupt.pdf", b"%PDF invalid")}).status_code == 422
    assert not Path("data/uploads").exists()
    assert len(api.get("/queue").json()) == 1


def test_health_checks_seeded_database_without_exposing_details(api, tmp_path, monkeypatch):
    result = api.get("/health")
    assert result.status_code == 200
    assert result.json() == {"status": "ready"}
    assert result.headers["Cache-Control"] == "no-store"
    path = tmp_path / "empty.sqlite"
    monkeypatch.setattr(web, "DB", path)
    assert api.get("/health").status_code == 503
    assert not path.exists()
    path.touch()
    assert api.get("/health").status_code == 503


def test_browser_does_not_cache_evidence(api):
    for path in ("/queue", "/image/1/0", "/audit/1"):
        assert api.get(path).headers["Cache-Control"] == "no-store"


def test_same_bytes_reopen_history_without_overwriting_the_source(api, monkeypatch):
    from pathlib import Path

    original = Path("demo.pdf").read_bytes()
    monkeypatch.setattr(web, "parse", lambda *_: pytest.fail("parsed same bytes twice"))
    upload = {"file": ("copy.pdf", original)}
    assert api.post("/upload", files=upload).json() == {
        "id": 1,
        "existing": True,
        "reviewed": False,
    }
    action = dict(
        actor="Reviewer", action="Escalated", opened=datetime.now(timezone.utc).isoformat()
    )
    assert api.post("/review/1", json=action).status_code == 200
    assert api.post("/upload", files=upload).json()["reviewed"]
    assert len(api.get("/queue").json()) == 1
    assert len(api.get("/audit/1").json()) == 2
    assert not Path("data/uploads").exists()


def test_reissued_invoice_checked_against_existing_extractions(api):
    before = api.get("/queue").json()[0]
    inv = generate(0, random.Random(42), "dev", [])
    new_bytes = render(inv, 0, extra="Reissued copy")
    result = api.post("/upload", files={"file": ("reissued.pdf", new_bytes)})
    assert result.json() == {"id": 2, "existing": False, "reviewed": False}
    cases = {row["id"]: row for row in api.get("/queue").json()}
    assert cases[1] == before
    assert cases[2]["decision"] == "REVIEW"
    assert "R_DUPLICATE_SUSPECT" in cases[2]["reasons"]
    assert api.get("/image/2/0").content.startswith(b"\x89PNG")


@pytest.mark.parametrize(
    ("key", "label", "value", "correction"),
    [
        ("number", "Invoice no", "INV-9999", "INV-2300"),
        ("total", "Grand total", "99999.00", "123400"),
        ("issued", "Invoice date", "2026-10-09", "2026-04-01"),
        ("gstin", "Supplier GSTIN", "07DEMOX1001Q1Z8", "07DEMOX1000Q1Z2"),
        ("cgst", "CGST", "99999.00", "0"),
    ],
)
def test_disputed_header_cannot_prefill_or_approve(api, key, label, value, correction):
    import json

    inv = generate(0, random.Random(42), "dev", [])
    raw = render(inv, 0, extra=f"{label}: {value}", hidden=True)
    uploaded = api.post("/upload", files={"file": ("demo.pdf", raw)}).json()
    invoice = next(row for row in api.get("/queue").json() if row["id"] == uploaded["id"])
    assert invoice["decision"] == "REVIEW"
    assert key in invoice["result"]["conflicts"]
    assert invoice["result"]["invoice"][key] is None
    assert key not in invoice["result"]["sources"]
    if key == "total":
        assert invoice["proposal"]["candidates"] == []
    action = dict(
        actor="Reviewer", action="Approved", opened=datetime.now(timezone.utc).isoformat()
    )
    for edits in ({}, {key: "  "}):
        assert api.post("/review/2", json=action | {"edits": edits}).status_code == 422
    assert len(api.get("/audit/2").json()) == 1
    assert api.post("/review/2", json=action | {"edits": {key: correction}}).status_code == 200
    payload = json.loads(api.get("/audit/2").json()[-1]["payload"])
    assert payload["before"][key] is None
    assert str(payload["after"][key]) == correction


def test_web_timeout_discards_staging_and_does_not_log_document(api, monkeypatch, caplog):
    from pathlib import Path

    monkeypatch.setattr(web, "DECODE_TIMEOUT", 0.001)
    response = api.post("/upload", files={"file": ("private.pdf", b"%PDF-private-sentinel")})
    assert response.status_code == 422
    assert "time limit" in response.json()["detail"]
    assert "Upload rejected (timeout)" in caplog.text
    assert "private" not in caplog.text
    assert not list(Path("data").glob("tmp*"))
    assert not Path("data/uploads").exists()
    assert len(api.get("/queue").json()) == 1


def test_upload_persists_evidence_and_reuses_bounded_render(api, monkeypatch):
    from pathlib import Path

    from ledgerlens.synthetic import digest

    inv = generate(1, random.Random(52), "dev", [])
    data = render(inv, 0)
    result = api.post("/upload", files={"file": ("../invoice.pdf", data)}).json()
    assert result["id"] == 2
    q = next(row for row in api.get("/queue").json() if row["id"] == 2)
    assert q["document_sha"] == digest(data)
    assert q["run"]["origin"] == "upload"
    assert q["run"]["timeout_seconds"] == 60
    assert q["run"]["model_calls"] == 0
    assert len(q["run"]["sources"]["web"]) == len(q["run"]["config_sha"]) == 64
    folder = Path("data/uploads") / digest(data)
    assert (folder / "document.json").is_file()
    assert (folder / "original").read_bytes() == data
    assert not Path("invoice.pdf").exists()
    monkeypatch.setattr(web, "page_image", lambda *_: pytest.fail("render repeated"))
    assert api.get("/image/2/0").content == (folder / "page-1.png").read_bytes()


def test_legacy_trace_keeps_only_actual_total(api):
    result = api.get("/trace/1")
    assert result.status_code == 200
    assert result.headers["Cache-Control"] == "no-store"
    assert result.json()["trace"] is None
    assert result.json()["policy_us"] >= 0
    assert api.get("/trace/99").status_code == 404


def test_trace_links_review_without_exposing_evidence(api):
    import json
    from pathlib import Path

    from ledgerlens.synthetic import digest

    payload = render(generate(1, random.Random(52), "dev", []), 0)
    upload = {"file": ("my-secret-source.pdf", payload)}
    key = api.post("/upload", files=upload).json()["id"]
    path = f"/trace/{key}"
    initial = api.get(path).json()
    trace = initial["trace"]
    assert initial["source"] == "upload"
    assert initial["review"] is None
    assert [s["name"] for s in trace["spans"]] == [
        "read",
        "local.extract",
        "rules.extract",
        "rules.match",
        "rules.validate",
        "local.match",
        "local.validate",
        "route",
    ]
    assert len({s["span_id"] for s in trace["spans"]} | {trace["root_id"]}) == 9
    stop = 0
    for span in trace["spans"]:
        assert stop <= span["offset_us"]
        stop = span["offset_us"] + span["duration_us"]
    assert stop <= trace["elapsed_us"]
    action = dict(
        actor="private-reviewer",
        action="Rejected",
        opened=(datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat(),
        edits={"supplier": "private-supplier"},
    )
    assert api.post(f"/review/{key}", json=action).status_code == 200
    assert api.post("/upload", files=upload).json()["existing"]
    response = api.get(path)
    updated = response.json()
    assert updated["trace"] == trace
    assert updated["review"] == "Rejected"
    assert updated["review_us"] >= 1_000_000
    row = next(d for d in api.get("/queue").json() if d["id"] == key)
    assert "trace" not in row
    for secret in [
        row["result"]["invoice"]["supplier"],
        row["result"]["invoice"]["number"],
        digest(payload),
        "private-reviewer",
        "private-supplier",
        "my-secret-source",
        str(Path.cwd()),
        "config_sha",
        "narration",
        "payload",
    ]:
        assert secret not in response.text
    with web.db() as con:
        evidence = json.loads(web.get(con, key)["evidence"])
        evidence["trace"]["spans"][0]["quote"] = "private-source"
        con.execute("UPDATE documents SET evidence=? WHERE id=?", (json.dumps(evidence), key))
    bad = api.get(path)
    assert bad.status_code == 409
    assert "private-source" not in bad.text
