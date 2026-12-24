"""Bound one local MicroInfer Qwen request. The caller owns the launch quota."""

import os
import re
import select
import subprocess
from dataclasses import dataclass
from pathlib import Path
from time import monotonic

THREADS = 2
MAX_TOKENS = 40
MAX_BYTES = 16_384
MAX_PROMPT = 1_536
COMMAND = ("build/qwen_stream", "models/qwen/int8.minf", "models/qwen/tokenizer.json")


class Failure(Exception):
    """Only constant codes may leave the adapter."""


@dataclass(frozen=True)
class Reply:
    text: str
    prompt_tokens: int
    generated_tokens: int


def decode(raw: bytes) -> Reply:
    """Validate the complete frame before using any generated text."""
    if len(raw) > MAX_BYTES or not raw.endswith(b"\n"):
        raise Failure("protocol")
    frames = raw[:-1].split(b"\n")
    if frames[-1].startswith(b"error\t"):
        raise Failure("refused")
    end = re.fullmatch(rb"done\t([0-9]{1,4})\t([0-9]{1,3})\t(stop|length)", frames.pop())
    if not end or not 0 < int(end[1]) <= 2048 - MAX_TOKENS + 1 or int(end[2]) != len(frames):
        raise Failure("protocol")
    if end[3] != b"stop" or len(frames) >= MAX_TOKENS:
        raise Failure("truncated")
    pieces = bytearray()
    for line in frames:
        part = re.fullmatch(rb"token\t([0-9]{1,6})\t((?:[a-fA-F0-9]{2})+)", line)
        if not part or int(part[1]) >= 151665 or int(part[1]) in (151643, 151645):
            raise Failure("protocol")
        pieces.extend(bytes.fromhex(part[2].decode("ascii")))
    try:
        return Reply(pieces.decode("utf-8"), int(end[1]), len(frames))
    except UnicodeDecodeError:
        raise Failure("protocol") from None


def _exchange(proc, request, deadline):
    # Non-blocking pipes bound startup, prompt handoff, decoding and shutdown together.
    reader, writer = proc.stdout.fileno(), proc.stdin.fileno()
    os.set_blocking(writer, False)
    raw = bytearray()
    while True:
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise Failure("timeout")
        readable, writable, _ = select.select([reader], [writer] if request else [], [], remaining)
        if writable:
            request = request[os.write(writer, request) :]
            if not request:
                proc.stdin.close()
        if readable:
            chunk = os.read(reader, 4096)
            if not chunk:
                break
            raw.extend(chunk)
            if len(raw) > MAX_BYTES:
                raise Failure("oversize")
    rc = proc.wait(timeout=max(0, deadline - monotonic()))
    if rc == os.EX_TEMPFAIL:
        raise Failure("busy")
    if rc or request:
        raise Failure("runtime")
    return decode(bytes(raw))


def generate(engine: Path, prompt: str, timeout: float) -> Reply:
    payload = prompt.encode()
    if not payload or len(payload) > MAX_PROMPT:
        raise Failure("oversize")
    request = f"generate\t{MAX_TOKENS}\t{payload.hex()}\n".encode("ascii")
    deadline = monotonic() + timeout
    try:
        with subprocess.Popen(
            COMMAND,
            cwd=engine,
            env={"THREADS": str(THREADS), "OMP_NUM_THREADS": "1", "VECLIB_MAXIMUM_THREADS": "1"},
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ) as proc:
            try:
                return _exchange(proc, request, deadline)
            finally:
                if proc.poll() is None:
                    proc.kill()
    except subprocess.TimeoutExpired:
        raise Failure("timeout") from None
    except OSError:
        raise Failure("runtime") from None
