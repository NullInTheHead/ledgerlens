import secrets
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ledgerlens.preview import preview


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    from contextlib import chdir

    base = tmp_path_factory.mktemp("isolated")
    with chdir(base):
        Path("data").mkdir()
        sentinel = Path("data/review.sqlite")
        sentinel.write_bytes(b"never-open-this-desk")
        passwd = secrets.token_urlsafe(24)
        app = preview(passwd)
        assert sentinel.read_bytes() == b"never-open-this-desk"
        assert not Path("data/dev").exists()
    with TestClient(app, base_url="http://127.0.0.1:8765") as test:
        yield test, ("demo", passwd)


@pytest.mark.parametrize(
    "path", ["/", "/queue", "/trace/1", "/image/1/0", "/static/app.js", "/other"]
)
def test_authentication_is_required_for_every_asset(client, path):
    http, auth = client
    response = http.get(path)
    assert response.status_code == 401
    assert not response.content
    assert response.headers["WWW-Authenticate"].startswith("Basic ")
    assert http.get(path, auth=("demo", secrets.token_hex())).status_code == 401
    assert http.get(path, auth=auth).headers["Cache-Control"] == "no-store"


def test_ephemeral_preview_has_three_synthetic_records(client):
    http, auth = client
    assert "data-readonly" in http.get("/", auth=auth).text
    rows = http.get("/queue", auth=auth).json()
    assert len(rows) == 3
    for item in rows:
        key = item["id"]
        assert "run" not in item and "document_sha" not in item
        assert http.get(f"/image/{key}/0", auth=auth).content.startswith(b"\x89PNG")
        assert len(http.get(f"/trace/{key}", auth=auth).json()["trace"]["spans"]) == 8
    assert http.get("/audit/1", auth=auth).status_code == 404
    assert (
        http.get("/queue", headers={"Sec-Fetch-Site": "cross-site"}, auth=auth).status_code == 403
    )
    assert http.get("/queue", headers={"host": "example.org"}, auth=auth).status_code == 400


@pytest.mark.parametrize("path", ["/upload", "/review/1", "/queue"])
def test_writes_are_denied_even_when_authenticated(client, path):
    http, auth = client
    assert http.post(path).status_code == 401
    assert http.post(path, auth=auth, content=b"unused").status_code == 405
    assert http.delete(path, auth=auth).status_code == 405


def test_preview_refuses_empty_or_short_passphrase():
    with pytest.raises(ValueError):
        preview("")
