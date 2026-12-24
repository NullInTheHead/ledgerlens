"""Import a local folder of synthetic documents into the existing review desk."""

import argparse
import json
import math
import os
import sqlite3
import stat
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

from . import web
from .bank_csv import MAX_ROWS, StatementError, statement
from .extract import Document, extract
from .models import CONFIG, Invoice, Payment
from .pipeline import assess
from .synthetic import digest

ROOT = Path(__file__).resolve().parent
STORE = Path("data/intake")
MAX_BYTES = 6_000_000
BATCH_BYTES = 32_000_000
MAX_FILES = 32


class Rejection(ValueError):
    """A fixed reason code suitable for logs."""


@dataclass
class Staged:
    position: int
    sha: str
    folder: Path
    kind: str
    payments: list[Payment]
    doc: Document | None = None
    seconds: float = 0.0

    @property
    def destination(self):
        return STORE / self.sha


def read_file(path):
    # A user may drop arbitrary filesystem objects into the intake folder.
    try:
        if not stat.S_ISREG(path.lstat().st_mode):
            raise Rejection("not_regular")
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise Rejection("not_regular")
            blob = stream.read(MAX_BYTES + 1)
    except OSError:
        raise Rejection("unreadable") from None
    if not blob:
        raise Rejection("empty")
    if len(blob) > MAX_BYTES:
        raise Rejection("oversized")
    return blob


def parse(folder: Path, timeout: float) -> Document:
    """Keep native PDF and image decoding in a child with a wall-clock deadline."""
    env = {
        key: os.environ[key]
        for key in ("HOME", "PATH", "TMPDIR", "LANG", "SYSTEMROOT")
        if key in os.environ
    }
    env.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", VECLIB_MAXIMUM_THREADS="1")
    try:
        subprocess.run(
            [sys.executable, "-m", "ledgerlens.intake_page", str(folder.resolve())],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            cwd=ROOT.parent,
            env=env,
            timeout=timeout,
            check=True,
        )
    except subprocess.TimeoutExpired:
        raise Rejection("decode_timeout") from None
    except subprocess.CalledProcessError:
        raise Rejection("invalid_or_unreadable_document") from None
    return Document.model_validate_json((folder / "document.json").read_text())


def stage(position, root, blob, timeout):
    sha = digest(blob)
    folder = root / sha
    folder.mkdir(mode=0o700)
    (folder / "original").write_bytes(blob)
    for magic, kind in (
        (b"%PDF-", "pdf"),
        (b"\xff\xd8\xff", "jpeg"),
        (b"\x89PNG\r\n\x1a\n", "png"),
    ):
        if blob.startswith(magic):
            start = perf_counter()
            doc = parse(folder, timeout)
            if doc.sha != sha:
                raise Rejection("source_mismatch")
            return Staged(position, sha, folder, kind, [], doc, perf_counter() - start)
    kind, payments = statement(blob)
    return Staged(position, sha, folder, kind, payments)


def collect(paths, root, timeout, existing):
    ready = []
    rejections = {}
    seen = set()
    total = 0
    for position, path in enumerate(paths, 1):
        try:
            blob = read_file(path)
            total += len(blob)
            if total > BATCH_BYTES:
                raise Rejection("batch_bytes_exceeded")
            sha = digest(blob)
            if sha in seen:
                raise Rejection("duplicate_file")
            seen.add(sha)
            if sha in existing:
                raise Rejection("already_in_desk")
            ready.append(stage(position, root, blob, timeout))
        except (Rejection, StatementError) as exc:
            rejections[position] = str(exc)
    return ready, rejections


def provenance(timeout):
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            timeout=3,
            check=True,
            capture_output=True,
            text=True,
        )
        revision = result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        revision = None
    modules = (
        "intake",
        "intake_page",
        "bank_csv",
        "extract",
        "decide",
        "pipeline",
        "web",
        "models",
    )
    vocabulary = sorted(Path("data/dev").glob("*.json"))
    info = {
        "vocabulary_sha": digest("".join(digest(p.read_bytes()) for p in vocabulary).encode()),
        "timeout_seconds": timeout,
        "method": "Quality gate",
        "policy": CONFIG,
        "decoder": "RapidOCR ONNX or PDF text layer",
        "versions": {name: version(name) for name in ("rapidocr", "pymupdf", "scikit-learn")},
        "sources": {name: digest((ROOT / f"{name}.py").read_bytes()) for name in modules},
    }
    return revision, digest(json.dumps(CONFIG, sort_keys=True).encode()), json.dumps(info)


def publish(item):
    """Rename only fully rendered private files. Never replace an existing original."""
    if item.destination.is_symlink():
        raise ValueError("Private store must not contain links")
    if item.destination.exists():
        if digest((item.destination / "original").read_bytes()) != item.sha:
            raise ValueError("Invalid object in private store")
        return
    for path in item.folder.iterdir():
        path.chmod(0o400)
    item.folder.rename(item.destination)


def save_batch(con, ready, rejections, run_info):
    con.execute("BEGIN IMMEDIATE")
    cursor = con.execute(
        "INSERT INTO intake_runs(version,commit_id,config_sha,provenance) VALUES (1,?,?,?)",
        run_info,
    )
    run = cursor.lastrowid
    candidates = []
    bank = {}
    for item in ready:
        if item.doc:
            if web.existing(con, item.sha):
                rejections[item.position] = "already_in_desk"
                continue
        else:
            if any(tx.ref in bank for tx in item.payments):
                rejections[item.position] = "overlapping_statement"
                continue
            if len(bank) + len(item.payments) > MAX_ROWS:
                rejections[item.position] = "statement_batch_limit"
                continue
            bank.update({tx.ref: tx for tx in item.payments})
        candidates.append(item)

    invoices = [item for item in candidates if item.doc]
    if invoices and not any(Path("data/dev").glob("*.json")):
        raise ValueError("Missing development vocabulary")
    cases = []
    for item in invoices:
        case = {
            "doc": item.doc,
            "path": str(item.destination / "original"),
            "read_time": item.seconds,
        }
        for backend in ("local", "rules"):
            start = perf_counter()
            result = extract(item.doc, backend)
            case[backend] = {"result": result, "seconds": perf_counter() - start}
        cases.append(case)

    history = [
        Invoice.model_validate(json.loads(r["evidence"])["result"]["invoice"])
        for r in con.execute("SELECT evidence FROM documents ORDER BY id")
    ]
    # An incomplete batch cannot establish uniqueness. Fail closed even if another
    # statement has an attractive candidate. Duplicate bytes do not lose evidence.
    incomplete = any(
        code not in {"already_in_desk", "duplicate_file"} for code in rejections.values()
    )
    assess(cases, [] if incomplete else list(bank.values()), history)
    for item in candidates:
        publish(item)
    documents = {item.sha: web.store(con, case) for item, case in zip(invoices, cases, strict=True)}
    for item in candidates:
        row = con.execute(
            "INSERT OR IGNORE INTO intake_files(sha,format,original_path,doc) VALUES (?,?,?,?)",
            (item.sha, item.kind, str(item.destination / "original"), documents.get(item.sha)),
        )
        if row.rowcount and item.payments:
            con.executemany(
                "INSERT INTO intake_transactions VALUES (?,?,?,?,?,?)",
                [
                    (item.sha, tx.ref, tx.day.isoformat(), tx.paise, tx.direction, tx.narration)
                    for tx in item.payments
                ],
            )
        con.execute("INSERT INTO intake_members VALUES (?,?)", (run, item.sha))
    con.executemany(
        "INSERT INTO intake_rejections VALUES (?,?,?)",
        [(run, pos, code) for pos, code in rejections.items()],
    )
    return {
        "run": run,
        "documents": len(invoices),
        "transactions": len(bank),
        "matching_enabled": bool(bank) and not incomplete,
        "rejections": rejections,
    }


def import_folder(folder: Path, timeout=60):
    if not math.isfinite(timeout) or not 0 < timeout <= 300:
        raise ValueError("Deadline must be in (0, 300] seconds")
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("Expected an input directory")
    paths = []
    for path in folder.iterdir():
        if len(paths) >= MAX_FILES:
            raise ValueError("Split larger folders into batches")
        paths.append(path)
    if not paths:
        raise ValueError("Empty input")
    if folder.resolve() in (Path.cwd(), Path("data").resolve()) or folder.resolve().is_relative_to(
        STORE.resolve()
    ):
        raise ValueError("Expected a dedicated input directory")
    STORE.mkdir(mode=0o700, parents=True, exist_ok=True)
    if STORE.is_symlink() or web.DB.is_symlink():
        raise ValueError("Local storage cannot be a symbolic link")
    if not web.DB.exists():
        web.DB.touch(mode=0o600, exist_ok=False)
    with web.db() as con:
        con.execute("PRAGMA foreign_keys=ON")
        for migration in ("schema.sql", "intake_v1.sql"):
            con.executescript((ROOT / migration).read_text())
        existing = {row["sha"] for row in con.execute("SELECT sha FROM documents")}
        with tempfile.TemporaryDirectory(dir=STORE) as work:
            ready, rejections = collect(sorted(paths), Path(work), timeout, existing)
            return save_batch(con, ready, rejections, provenance(timeout))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "--timeout", type=float, default=60, help="Decoder seconds per file, max 300"
    )
    args = parser.parse_args()
    try:
        result = import_folder(args.folder, args.timeout)
    except (OSError, ValueError, sqlite3.Error):
        parser.exit(2, "Import failed. Check the folder, limits, database and dev fixtures.\n")
    print(json.dumps(result, sort_keys=True))
    return int(
        any(
            code not in {"already_in_desk", "duplicate_file"}
            for code in result["rejections"].values()
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
