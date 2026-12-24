"""Exercise the interactive preview CLI on a clean CI runner. Never log credentials."""

import base64
import json
import os
import pty
import secrets
import select
import signal
import subprocess
import sys
import termios
import time
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def wait_for(master, proc, marker):
    deadline = time.monotonic() + 60
    data = bytearray()
    while marker not in data:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or proc.poll() is not None or len(data) > 32768:
            raise RuntimeError("Preview did not reach its expected startup state")
        if select.select([master], [], [], min(remaining, 1))[0]:
            data.extend(os.read(master, 4096))
    return data


@contextmanager
def running_preview(folder):
    # A new session prevents getpass from opening the caller's controlling terminal.
    master, slave = pty.openpty()
    env = {
        "PATH": os.environ["PATH"],
        "PYTHONPATH": str(ROOT),
        "HOME": str(folder),
        "TMPDIR": str(folder),
        "PYTHONDONTWRITEBYTECODE": "1",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "VECLIB_MAXIMUM_THREADS": "1",
    }
    try:
        with subprocess.Popen(
            [sys.executable, "-m", "ledgerlens.preview"],
            env=env,
            cwd=folder,
            start_new_session=True,
            stdin=slave,
            stdout=slave,
            stderr=slave,
        ) as proc:
            try:
                wait_for(master, proc, b"temporary demo passphrase")
                if termios.tcgetattr(slave)[3] & termios.ECHO:
                    raise RuntimeError("Passphrase prompt did not disable echo")
                password = secrets.token_urlsafe(32).encode("ascii")
                os.write(master, password + b"\n")
                output = wait_for(master, proc, b"(Press CTRL+C to quit)")
                address = output.partition(b"Uvicorn running on ")[2]
                if password in output or b"http://127.0.0.1:8765" not in address:
                    raise RuntimeError("Preview terminal or loopback check failed")
                yield "Basic " + base64.b64encode(b"demo:" + password).decode("ascii")
            finally:
                if proc.poll() is None:
                    proc.send_signal(signal.SIGINT)
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        raise
        if proc.returncode not in (0, -signal.SIGINT):
            raise RuntimeError("Preview exited unexpectedly")
    finally:
        os.close(master)
        os.close(slave)


def request(path, status, authorization=None, method="GET"):
    # Direct loopback socket, with no environment proxies or redirect following.
    connection = HTTPConnection("127.0.0.1", 8765, timeout=5)
    try:
        headers = {"Authorization": authorization} if authorization else {}
        connection.request(method, path, headers=headers)
        response = connection.getresponse()
        if response.status != status or response.getheader("Cache-Control") != "no-store":
            raise RuntimeError(f"Unexpected response to {method} {path}")
        if status == 401 and not response.getheader("WWW-Authenticate", "").startswith("Basic "):
            raise RuntimeError("Missing authentication challenge")
        return response.read()
    finally:
        connection.close()


def main():
    with TemporaryDirectory() as directory:
        folder = Path(directory)
        data = folder / "data"
        data.mkdir()
        desk = data / "review.sqlite"
        sentinel = b"existing desk must stay untouched"
        desk.write_bytes(sentinel)
        with running_preview(folder) as auth:
            for path in ("/", "/queue", "/image/1/0", "/trace/1", "/static/app.js"):
                if request(path, 401):
                    raise RuntimeError("Anonymous response exposed content")
            if b"data-readonly" not in request("/", 200, auth):
                raise RuntimeError("Expected the read-only interface")
            initial = request("/queue", 200, auth)
            if len(json.loads(initial)) != 3:
                raise RuntimeError("Unexpected fixture count")
            if not request("/image/1/0", 200, auth).startswith(b"\x89PNG"):
                raise RuntimeError("Missing synthetic preview")
            if len(json.loads(request("/trace/1", 200, auth))["trace"]["spans"]) != 8:
                raise RuntimeError("Expected a recorded document trace")
            for path in ("/review/1", "/upload"):
                request(path, 401, method="POST")
                request(path, 405, auth, "POST")
            if request("/queue", 200, auth) != initial:
                raise RuntimeError("Read-only snapshot changed")
        if desk.read_bytes() != sentinel or list(data.iterdir()) != [desk]:
            raise RuntimeError("Preview touched the existing desk")
    print("Loopback preview passed authentication, isolation, read-only and shutdown checks.")


if __name__ == "__main__":
    main()
