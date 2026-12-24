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
    assert api.post("/upload", files={"file": ("corrupt.pdf", b"%PDF invalid")}).status_code == 422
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
