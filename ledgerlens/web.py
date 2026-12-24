"""Loopback-only synthetic review console."""

import io
import json
import logging
import sqlite3
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .extract import Extraction, ingest, page_image
from .ingestion import Rejection, desk_run, parse, prepared_case
from .models import CONFIG, Invoice
from .otlp import export_request
from .pipeline import assess, dataset, route
from .synthetic import LABELS, digest
from .tracing import Journey, project

ROOT = Path(__file__).parent
DB = Path("data/review.sqlite")
DECODE_TIMEOUT = 60
LOGGER = logging.getLogger(__name__)
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


@app.middleware("http")
async def local_only(request: Request, call_next):
    origin = request.headers.get("origin")
    if (
        request.method == "POST"
        and origin
        and origin != "http://" + request.headers.get("host", "")
    ):
        return Response(status_code=403)
    try:
        size = int(request.headers.get("content-length", 0))
    except ValueError:
        return Response(status_code=400)
    if not 0 <= size <= 6_100_000:
        LOGGER.warning("Request rejected (size)")
        return Response(status_code=413)
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; "
        "frame-ancestors 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    if not request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@contextmanager
def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    try:
        with con:
            yield con
    finally:
        con.close()


def event(con, key, actor, action, payload):
    con.execute(
        "INSERT INTO audit(doc,actor,action,payload) VALUES (?,?,?,?)",
        (key, actor, action, json.dumps(payload)),
    )


def store(con, case, *, run=None):
    start = perf_counter()
    d = route(case, "Quality gate")
    if trace := case.get("trace"):
        trace.record("route", start, perf_counter())
        d["trace"] = trace.finish()
    doc = case["doc"]
    evidence = jsonable_encoder(
        {
            **d,
            "mode": doc.mode,
            "quality": doc.quality,
            "pages": doc.pages,
            "config": CONFIG,
            "run": run,
            "document_sha": doc.sha,
        }
    )
    row = con.execute(
        "INSERT OR IGNORE INTO documents(sha,path,evidence) VALUES (?,?,?)",
        (doc.sha, case["path"], json.dumps(evidence)),
    )
    if row.rowcount:
        event(con, row.lastrowid, "LedgerLens", d["decision"], d["reasons"])
    return con.execute("SELECT id FROM documents WHERE sha=?", (doc.sha,)).fetchone()[0]


EDITABLE = {"number", "issued", "supplier", "gstin", "total", "cgst", "sgst", "igst"}


def clear_conflicts(result):
    """Withhold disputed fields from matching and from display, including legacy records."""
    for field in result["conflicts"]:
        if field in LABELS:
            result["invoice"][field] = None
            result["sources"].pop(field, None)


def history_for_desk(con):
    history = []
    for row in con.execute("SELECT evidence FROM documents ORDER BY id"):
        result = json.loads(row["evidence"])["result"]
        clear_conflicts(result)
        history.append(Invoice.model_validate(result["invoice"]))
    return history


def assess_for_desk(cases, bank, history=()):
    """Keep the raw extractor measurable in benchmarks. Never prefill conflicting headers."""
    for case in cases:
        for backend in ("rules", "local"):
            result = case[backend]["result"]
            if result.conflicts:
                data = result.model_dump()
                clear_conflicts(data)
                case[backend]["result"] = Extraction.model_validate(data)
    return assess(cases, bank, history)


def seed():
    records, bank = dataset("dev")
    paths = [p for p, _ in records[:26]]
    cases = []
    for path in paths:
        start = perf_counter()
        doc = ingest(path.read_bytes(), Path("data/cache"))
        cases.append(prepared_case(doc, path, perf_counter() - start, started_at=start))
    assess_for_desk(cases, bank)
    run = desk_run("seed", bank)
    with db() as con:
        con.executescript((ROOT / "schema.sql").read_text())
        for case in cases:
            store(con, case, run=run)


def get(con, key):
    row = con.execute("SELECT * FROM documents WHERE id=?", (key,)).fetchone()
    if not row:
        raise HTTPException(404, "Unknown document")
    return row


@app.get("/")
def index():
    return FileResponse(ROOT / "static/index.html")


@app.get("/health")
def health():
    """Probe both tables without returning invoice details or creating a database."""
    try:
        if DB.is_file():
            with db() as con:
                row = con.execute("SELECT 1 FROM documents d JOIN audit a ON a.doc=d.id LIMIT 1")
                if row.fetchone():
                    return {"status": "ready"}
    except sqlite3.Error:
        pass
    raise HTTPException(503, "Review desk unavailable")


@app.get("/queue")
def queue():
    with db() as con:
        rows = con.execute(
            """SELECT d.*, (
                SELECT action FROM audit
                WHERE doc=d.id AND actor!='LedgerLens'
                ORDER BY id DESC LIMIT 1
            ) AS outcome FROM documents d"""
        )
        out = []
        for row in rows:
            payload = json.loads(row["evidence"])
            payload.pop("trace", None)
            clear_conflicts(payload["result"])
            out.append(dict(id=row["id"], outcome=row["outcome"], **payload))
    return sorted(
        out,
        key=lambda r: (
            bool(r["outcome"]),
            -len(r["reasons"]),
            -len(r["findings"]),
            r["id"],
        ),
    )


@app.get("/trace/{key}", response_model=Journey)
def journey(key: int):
    with db() as con:
        row = get(con, key)
        action = con.execute(
            "SELECT action, payload FROM audit WHERE doc=? AND actor!='LedgerLens' "
            "ORDER BY id DESC LIMIT 1",
            (key,),
        ).fetchone()
        try:
            return project(json.loads(row["evidence"]), action)
        except (ValueError, TypeError, KeyError, OverflowError, AttributeError):
            raise HTTPException(409, "Trace unavailable for this record") from None


@app.get("/trace/{key}/otlp")
def download_otlp(key: int):
    try:
        payload = export_request(journey(key).trace)
    except ValueError:
        raise HTTPException(409, "A complete trace is required for OTLP export") from None
    return JSONResponse(
        payload, headers={"Content-Disposition": 'attachment; filename="ledgerlens-otlp.json"'}
    )


@app.get("/image/{key}/{page}")
def preview(key: int, page: int):
    with db() as con:
        row = get(con, key)
    if not 0 <= page < json.loads(row["evidence"])["pages"]:
        raise HTTPException(404)
    blob = Path(row["path"]).read_bytes()
    if digest(blob) != row["sha"]:
        raise HTTPException(409, "Source changed")
    path = Path(row["path"])
    if path.name == "original":
        cached = path.parent / f"page-{page + 1}.png"
        if cached.is_file():
            return Response(cached.read_bytes(), media_type="image/png")
    stream = io.BytesIO()
    page_image(blob, page).save(stream, format="PNG")
    return Response(stream.getvalue(), media_type="image/png")


def refused(code, status, message):
    # Never include raw exception text, filenames, paths or invoice content.
    LOGGER.warning("Upload rejected (%s)", code)
    raise HTTPException(status, message)


@app.post("/upload")
def upload(file: UploadFile):
    blob = file.file.read(6_000_001)
    if not 0 < len(blob) <= 6_000_000:
        refused("size", 413, "Use a non-empty document up to 6 MB.")
    if not blob.startswith((b"%PDF", b"\x89PNG", b"\xff\xd8")):
        refused("type", 415, "Expected a PDF, PNG or JPEG.")
    sha = digest(blob)
    with db() as con:
        previous = existing(con, sha)
        if previous:
            return previous

    _, bank = dataset("dev")
    target = Path("data/uploads") / sha
    run = desk_run("upload", bank, DECODE_TIMEOUT)
    with tempfile.TemporaryDirectory(dir=DB.parent) as name:
        folder = Path(name)
        (folder / "original").write_bytes(blob)
        start = perf_counter()
        try:
            doc = parse(folder, DECODE_TIMEOUT)
        except Rejection as exc:
            if str(exc) == "decode_timeout":
                refused("timeout", 422, "Reading the document exceeded the time limit.")
            refused("document", 422, "Unable to read this document.")
        if doc.sha != sha:
            refused("digest", 422, "Uploaded source changed.")
        case = prepared_case(doc, target / "original", perf_counter() - start, started_at=start)
        # Decode outside the transaction. A simultaneous duplicate can still win the race.
        with db() as con:
            con.execute("BEGIN IMMEDIATE")
            previous = existing(con, sha)
            if previous:
                return previous
            assess_for_desk([case], bank, history_for_desk(con))
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            if target.exists() or target.is_symlink():
                refused("existing_source", 409, "An untracked source needs local inspection.")
            for path in folder.iterdir():
                path.chmod(0o400)
            key = store(con, case, run=run)
            folder.rename(target)
            return {"id": key, "existing": False, "reviewed": False}


def existing(con, sha):
    row = con.execute(
        """SELECT id, EXISTS(
            SELECT 1 FROM audit WHERE doc=d.id AND actor!='LedgerLens'
        ) AS reviewed FROM documents d WHERE sha=?""",
        (sha,),
    ).fetchone()
    if row:
        return {"id": row["id"], "existing": True, "reviewed": bool(row["reviewed"])}
    return None


class Action(BaseModel):
    actor: str = Field(min_length=1, max_length=60)
    action: Literal["Approved", "Rejected", "Duplicate", "Escalated"]
    edits: dict[str, str] = Field(default_factory=dict, max_length=12)
    opened: datetime


@app.post("/review/{key}")
def review(key: int, body: Action):
    now = datetime.now(timezone.utc)
    if (
        body.opened.tzinfo is None
        or body.opened > now
        or not body.actor.strip()
        or body.actor.strip() == "LedgerLens"
    ):
        raise HTTPException(422, "Invalid reviewer or start time")
    with db() as con:
        con.execute("BEGIN IMMEDIATE")
        row = get(con, key)
        if con.execute(
            "SELECT 1 FROM audit WHERE doc=? AND actor!='LedgerLens'", (key,)
        ).fetchone():
            raise HTTPException(409, "Already reviewed")
        result = json.loads(row["evidence"])["result"]
        clear_conflicts(result)
        before = result["invoice"]
        if not set(body.edits) <= EDITABLE:
            raise HTTPException(422)
        if body.action == "Approved":
            conflicts = set(result["conflicts"])
            if conflicts - EDITABLE:
                raise HTTPException(422, "Unresolved document conflict. Escalate for review.")
            if any(not body.edits.get(k, "").strip() for k in conflicts):
                raise HTTPException(422, "Check the source and enter every disputed value first.")
        try:
            after = Invoice.model_validate(
                before | {k: v or None for k, v in body.edits.items()}
            ).model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(422, "Date must be ISO and amounts must be integer paise") from exc
        event(
            con,
            key,
            body.actor.strip(),
            body.action,
            dict(
                opened=body.opened.isoformat(),
                seconds=(now - body.opened).total_seconds(),
                before=before,
                after=after,
            ),
        )
    return {"ok": True}


@app.get("/audit/{key}")
def audit(key: int):
    with db() as con:
        return [dict(r) for r in con.execute("SELECT * FROM audit WHERE doc=? ORDER BY id", (key,))]


if __name__ == "__main__":
    seed()
