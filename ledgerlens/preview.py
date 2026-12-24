"""Serve a password-protected, read-only synthetic snapshot on loopback."""

import base64
import getpass
import json
import secrets
import sys
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn
from fastapi import FastAPI, Request, Response
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import web
from .extract import field_of, train
from .synthetic import build

ROOT = Path(__file__).resolve().parent
SECURITY = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
    "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
}


def encode(value):
    return json.dumps(value).encode(), "application/json"


def snapshot():
    """Run once, before starting any threads. Never resolve the existing review database."""
    expected = json.loads((ROOT.parent / "docs/dev.json").read_text())
    static = ROOT / "static"
    page = (static / "index.html").read_text().replace("<body>", "<body data-readonly>")
    page = page.replace("Synthetic data · Local only", "Read only · 3 synthetic invoices")
    assets = {
        "/": (page.encode(), "text/html"),
        "/static/app.js": ((static / "app.js").read_bytes(), "text/javascript"),
        "/static/app.css": ((static / "app.css").read_bytes(), "text/css"),
    }
    with TemporaryDirectory() as folder, chdir(folder):
        # A new checkout and an existing private desk get the same three inputs.
        if Path("data/review.sqlite") != web.DB:
            raise ValueError("The preview needs the default relative database path")
        manifest = build("dev", n=3)
        if any(manifest[f"{i:03}.pdf"] != expected[f"{i:03}.pdf"] for i in range(3)):
            raise ValueError("Synthetic fixture mismatch")
        Path("docs").mkdir()
        Path("docs/dev.json").write_text(json.dumps(manifest))
        train.cache_clear()
        field_of.cache_clear()
        try:
            web.seed()
            queue = web.queue()
            for row in queue:
                key = row["id"]
                row.pop("document_sha")
                row.pop("run")
                assets[f"/trace/{key}"] = encode(web.journey(key).model_dump())
                for index in range(row["pages"]):
                    image = web.preview(key, index)
                    assets[f"/image/{key}/{index}"] = (image.body, "image/png")
            assets["/queue"] = encode(queue)
        finally:
            train.cache_clear()
            field_of.cache_clear()
    return assets


def preview(password: str):
    if not password.isascii() or not password.isprintable() or len(password.strip()) < 16:
        raise ValueError("Use a unique passphrase of at least 16 printable ASCII characters.")
    expected = b"Basic " + base64.b64encode(("demo:" + password).encode("ascii"))
    assets = snapshot()
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.api_route(
        "/{path:path}", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
    )
    async def serve(request: Request):
        credentials = request.headers.get("authorization", "").encode("latin-1")
        if not secrets.compare_digest(credentials, expected):
            return Response(
                status_code=401,
                headers=SECURITY | {"WWW-Authenticate": 'Basic realm="LedgerLens preview"'},
            )
        if request.method not in {"GET", "HEAD"}:
            return Response(status_code=405, headers=SECURITY | {"Allow": "GET, HEAD"})
        if request.headers.get("sec-fetch-site") == "cross-site":
            return Response(status_code=403, headers=SECURITY)
        asset = assets.get(request.url.path)
        if asset is None:
            return Response(status_code=404, headers=SECURITY)
        body, mime = asset
        return Response(content=body, media_type=mime, headers=SECURITY)

    return app


def main():
    if not sys.stdin.isatty():
        raise SystemExit("Start the preview from an interactive terminal.")
    try:
        app = preview(getpass.getpass("Choose a temporary demo passphrase (16+ characters): "))
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    print("Open http://127.0.0.1:8765 in a private window. Sign in as demo.")
    uvicorn.run(app, host="127.0.0.1", port=8765, access_log=False, proxy_headers=False)


if __name__ == "__main__":
    main()
