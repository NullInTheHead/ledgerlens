"""Short-lived, single-thread llama.cpp server using an existing local GGUF."""

import json
import os
import secrets
import socket
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

# This is the Q4_K_M blob of gemma3:1b, not a personalized Ollama model.
WEIGHTS = "7cd4618c1faf8b7233c6c906dac1694b6a47684b37b8895d470ac688520b9c01"
GGUF = Path.home() / ".ollama/models/blobs" / ("sha256-" + WEIGHTS)
SERVER = Path("/Applications/Ollama.app/Contents/Resources/llama-server")
SETTINGS = {
    "temperature": 0,
    "seed": 120,
    "n_predict": 80,
    "cache_prompt": False,
    "stop": ["<end_of_turn>"],
}


def request(port, path, payload=None, timeout=90, *, key):
    """Do not forward requests through environment proxies or follow redirects."""
    from http.client import HTTPConnection

    conn = HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        body = json.dumps(payload).encode() if payload is not None else None
        headers = {"Content-Type": "application/json", "Authorization": "Bearer " + key}
        conn.request("POST" if body else "GET", path, body, headers)
        response = conn.getresponse()
        raw = response.read(32_768)
        if response.status != 200:
            raise RuntimeError(f"Local runtime returned HTTP {response.status}")
        return json.loads(raw)
    finally:
        conn.close()


@contextmanager
def exclusive(path: Path, timeout=900):
    import fcntl

    deadline = time.monotonic() + timeout
    with path.open("a") as lock:
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise TimeoutError("Another local job still owns the resource lock") from None
                time.sleep(2)
        yield


@contextmanager
def runtime(server: Path, gguf: Path, log: Path, settings=SETTINGS, *, context=512):
    """Keep the model alive for one small batch, then always terminate the process."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    key = secrets.token_urlsafe(24)
    args = [
        str(server),
        "-m",
        str(gguf),
        "--device",
        "none",
        "--gpu-layers",
        "0",
        "--threads",
        "1",
        "--threads-batch",
        "1",
        "--ctx-size",
        str(context),
        "--parallel",
        "1",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--api-key",
        key,
        "--no-webui",
        "--no-warmup",
    ]
    env = {**os.environ, "OMP_NUM_THREADS": "1", "VECLIB_MAXIMUM_THREADS": "1"}
    with log.open("ab") as output:
        proc = subprocess.Popen(args, stdout=output, stderr=subprocess.STDOUT, env=env)
        try:
            deadline = time.monotonic() + 150
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError(f"Server failed to start. Inspect {log}")
                try:
                    if request(port, "/health", timeout=2, key=key).get("status") == "ok":
                        break
                except (OSError, RuntimeError):
                    pass
                time.sleep(1)
            else:
                raise TimeoutError("Server startup exceeded 150 seconds")

            def generate(prompt, schema):
                if proc.poll() is not None:
                    raise RuntimeError("Local runtime exited")
                return request(
                    port,
                    "/completion",
                    {**settings, "prompt": prompt, "json_schema": schema},
                    key=key,
                )

            yield generate
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
