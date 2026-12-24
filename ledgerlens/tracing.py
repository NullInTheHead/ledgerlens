"""Local, allowlisted traces. Never serialize a document, exception or reviewer into a span."""

import json
import secrets
from time import perf_counter
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Stage = Literal[
    "read",
    "rules.extract",
    "local.extract",
    "rules.match",
    "local.match",
    "rules.validate",
    "local.validate",
    "route",
]


class SafeRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Span(SafeRecord):
    name: Stage
    span_id: str = Field(pattern=r"^[0-9a-f]{16}$")
    offset_us: int = Field(ge=0)
    duration_us: int = Field(ge=0)


class Trace(SafeRecord):
    """All child spans share one document root. Times use a monotonic process clock."""

    trace_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    root_id: str = Field(pattern=r"^[0-9a-f]{16}$")
    elapsed_us: int = Field(ge=0)
    spans: list[Span] = Field(max_length=8)


class Recorder:
    def __init__(self, start: float, seconds: float):
        self.start = start
        self.spans = []
        self.record("read", start, start + seconds)

    def record(self, name: Stage, start: float, end: float):
        offset = round((start - self.start) * 1e6)
        self.spans.append(
            Span(
                name=name,
                span_id=secrets.token_hex(8),
                offset_us=offset,
                duration_us=round((end - self.start) * 1e6) - offset,
            )
        )

    def finish(self):
        return Trace(
            trace_id=secrets.token_hex(16),
            root_id=secrets.token_hex(8),
            elapsed_us=round((perf_counter() - self.start) * 1e6),
            spans=self.spans,
        )


class Journey(SafeRecord):
    """A small projection that also works for desks created before tracing."""

    source: Literal["seed", "upload", "batch", "legacy"]
    mode: Literal["PDF", "OCR"]
    pages: int = Field(ge=1, le=5)
    fields: int = Field(ge=0)
    conflicts: int = Field(ge=0)
    findings: int = Field(ge=0)
    candidates: int = Field(ge=0)
    match: Literal["NO_MATCH", "AMBIGUOUS", "MATCHED_HIGH", "PARTIAL"]
    decision: Literal["REVIEW", "PROPOSE"]
    reasons: int = Field(ge=0)
    policy_us: int = Field(ge=0)
    trace: Trace | None
    review: Literal["Approved", "Rejected", "Duplicate", "Escalated"] | None
    review_us: int | None = Field(ge=0)


def project(evidence, action):
    # Explicit construction is important. New evidence attributes must stay private by default.
    run = evidence.get("run") or {}
    result = evidence["result"]
    seconds = json.loads(action["payload"]).get("seconds") if action else None
    return Journey(
        source="batch" if "intake_run" in run else run.get("origin", "legacy"),
        mode=evidence["mode"],
        pages=evidence["pages"],
        fields=len(result["sources"]),
        conflicts=len(result["conflicts"]),
        findings=len(evidence["findings"]),
        candidates=len(evidence["proposal"]["candidates"]),
        match=evidence["proposal"]["status"],
        decision=evidence["decision"],
        reasons=len(evidence["reasons"]),
        policy_us=round(evidence["seconds"] * 1e6),
        trace=evidence.get("trace"),
        review=action["action"] if action else None,
        review_us=round(seconds * 1e6) if isinstance(seconds, (int, float)) else None,
    )
