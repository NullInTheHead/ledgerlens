import json
import random
import sqlite3
import stat
from pathlib import Path

import pytest

from ledgerlens import intake, web
from ledgerlens.extract import field_of, train
from ledgerlens.synthetic import build, digest, generate, render


@pytest.fixture
def inbox(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(web, "DB", Path("data/review.sqlite"))
    build("dev", n=3)
    folder = tmp_path / "incoming"
    folder.mkdir()
    inv = generate(0, random.Random(42), "dev", [])
    data = render(inv, 0)
    # File signatures and CSV headers decide the type, not filenames.
    (folder / "invoice.csv").write_bytes(data)
    (folder / "statement.pdf").write_text(
        f"ref,day,paise,narration,direction\nT1,{inv.issued},{inv.total},"
        f"NEFT/{inv.supplier}/{inv.number},debit\n"
    )
    train.cache_clear()
    field_of.cache_clear()
    try:
        yield folder
    finally:
        train.cache_clear()
        field_of.cache_clear()


def test_import_immutable_original_and_replay(inbox, monkeypatch):
    original = (inbox / "invoice.csv").read_bytes()
    outcome = intake.import_folder(inbox, timeout=90)
    assert outcome == dict(run=1, documents=1, transactions=1, matching_enabled=True, rejections={})
    source = intake.STORE / digest(original)
    assert not stat.S_IMODE((source / "original").stat().st_mode) & 0o222
    assert (source / "original").read_bytes() == original == (inbox / "invoice.csv").read_bytes()
    assert (source / "page-1.png").read_bytes().startswith(b"\x89PNG")
    metadata = json.loads((source / "pages.json").read_text())
    assert metadata[0]["mean_confidence"] == 1.0
    assert metadata[0]["text_words"][0]["text"]
    assert json.loads((source / "document.json").read_text())["spans"]
    assert web.queue()[0]["proposal"]["status"] == "MATCHED_HIGH"
    assert web.queue()[0]["decision"] == "PROPOSE"
    assert web.journey(1).source == "batch"
    assert len(web.journey(1).trace.spans) == 8
    with web.db() as con:
        web.event(con, 1, "Example", "Approved", {"test": True})
        run = json.loads(con.execute("SELECT provenance FROM intake_runs").fetchone()[0])
        assert len(run["sources"]["intake_page"]) == 64
    before = web.audit(1)
    monkeypatch.setattr(intake, "parse", lambda *_: pytest.fail("repeated source decoded again"))
    reimport = intake.import_folder(inbox, timeout=90)
    assert reimport["rejections"] == {1: "already_in_desk"}
    assert web.audit(1) == before
    with web.db() as con:
        assert con.execute("SELECT COUNT(*) FROM intake_transactions").fetchone()[0] == 1
        assert con.execute("SELECT COUNT(*) FROM intake_runs").fetchone()[0] == 2
        assert con.execute("PRAGMA foreign_key_check").fetchall() == []
        with pytest.raises(sqlite3.IntegrityError):
            con.execute("UPDATE audit SET actor='Changed'")


def test_hard_deadline_and_private_rejection(inbox):
    private = "private-sample"
    (inbox / (private + ".txt")).write_text("unknown columns\n" + private)
    (inbox / "symbolic").symlink_to(inbox / "invoice.csv")
    result = intake.import_folder(inbox, timeout=0.001)
    assert not result["matching_enabled"]
    assert "decode_timeout" in result["rejections"].values()
    assert "not_regular" in result["rejections"].values()
    assert private not in json.dumps(result)
    assert not any(p.name.startswith("tmp") for p in intake.STORE.iterdir())
    assert not web.queue()
    with web.db() as con:
        rows = con.execute("SELECT code FROM intake_rejections").fetchall()
        assert all(private not in row["code"] for row in rows)


def test_overlapping_statements_disable_matching(inbox, monkeypatch):
    from ledgerlens.extract import ingest

    monkeypatch.setattr(
        intake, "parse", lambda folder, timeout: ingest((folder / "original").read_bytes())
    )
    (inbox / "second").write_text(
        "ref,day,paise,narration,direction\nT1,2026-04-03,100,Other,credit"
    )
    result = intake.import_folder(inbox)
    assert "overlapping_statement" in result["rejections"].values()
    assert not result["matching_enabled"]
    assert web.queue()[0]["decision"] == "REVIEW"


@pytest.mark.parametrize("limit", [float("nan"), float("inf"), -1, 0, 301])
def test_unbounded_time_is_rejected(tmp_path, limit):
    with pytest.raises(ValueError, match="Deadline"):
        intake.import_folder(tmp_path, timeout=limit)


def test_reject_big_and_empty_files_without_retaining_bytes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "incoming"
    folder.mkdir()
    (folder / "empty").touch()
    (folder / "large").write_bytes(b"W" * (intake.MAX_BYTES + 1))
    result = intake.import_folder(folder)
    assert result["rejections"] == {1: "empty", 2: "oversized"}
    assert not list(intake.STORE.iterdir())


@pytest.mark.parametrize("image_format", ["JPEG", "PNG"])
def test_image_metadata_with_deterministic_ocr(tmp_path, monkeypatch, image_format):
    from PIL import Image

    from ledgerlens import extract
    from ledgerlens.intake_page import write_evidence

    image = Image.new("RGB", (100, 60), "white")
    image.save(tmp_path / "original", format=image_format)
    spans = [
        extract.Span(page=0, box=[0.1, 0.1, 0.6, 0.2], quote="Synthetic", score=0.97),
        extract.Span(page=0, box=[0.1, 0.2, 0.6, 0.3], quote="text", score=0.73),
    ]
    monkeypatch.setattr(extract, "ocr", lambda im, n: spans)
    write_evidence(tmp_path)
    page = json.loads((tmp_path / "pages.json").read_text())[0]
    assert page["mean_confidence"] == pytest.approx(0.85)
    assert page["below_0_8"] == 0.5
    assert json.loads((tmp_path / "document.json").read_text())["spans"][1]["quote"] == "text"


def test_cli_exit_is_nonzero_without_echoing_rows(tmp_path, monkeypatch, capsys):
    import sys

    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "incoming"
    folder.mkdir()
    (folder / "private_demo.csv").write_text(
        "ref,day,paise,narration,direction\nT01,2026-05-02,-1,private_demo,debit"
    )
    monkeypatch.setattr(sys, "argv", ["intake", str(folder)])
    assert intake.main() == 1
    result = capsys.readouterr()
    assert "private_demo" not in result.out + result.err
    assert json.loads(result.out)["rejections"] == {"1": "invalid_integer_paise"}
