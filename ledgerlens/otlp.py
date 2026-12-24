"""Build an offline OTLP/JSON ExportTraceServiceRequest with no original identifiers."""

import secrets
from time import time_ns

from .tracing import Trace

STAGES = (
    "read",
    "local.extract",
    "rules.extract",
    "rules.match",
    "rules.validate",
    "local.match",
    "local.validate",
    "route",
)


def new_id(size):
    # OTLP forbids all-zero IDs. Never accept an ID from storage or request headers.
    while True:
        value = secrets.token_hex(size)
        if int(value, 16):
            return value


def export_request(trace: Trace | None):
    if trace is None or tuple(s.name for s in trace.spans) != STAGES:
        raise ValueError("A complete recorded journey is required")
    # Stored spans use monotonic offsets. Anchor the root end at export time so
    # no document creation date, absolute processing time or review time is shared.
    end = time_ns()
    start = end - trace.elapsed_us * 1000
    if not 0 < start <= end < 2**64:
        raise ValueError("Invalid root interval")
    trace_id = new_id(16)
    ids = set()

    def span(name, begin, finish):
        key = new_id(8)
        while key in ids:
            key = new_id(8)
        ids.add(key)
        return {
            "name": name,
            "kind": 1,
            "traceId": trace_id,
            "spanId": key,
            "startTimeUnixNano": str(begin),
            "endTimeUnixNano": str(finish),
        }

    root = span("ledgerlens.process", start, end)
    root["attributes"] = [{"key": "ledgerlens.clock.rebased", "value": {"boolValue": True}}]
    spans = [root]
    previous = start
    for stage, record in zip(STAGES, trace.spans, strict=True):
        begin = start + record.offset_us * 1000
        finish = begin + record.duration_us * 1000
        if not previous <= begin <= finish <= end:
            raise ValueError("Invalid stage interval")
        child = span("ledgerlens." + stage, begin, finish)
        child["parentSpanId"] = root["spanId"]
        spans.append(child)
        previous = finish
    resource = {"attributes": [{"key": "service.name", "value": {"stringValue": "ledgerlens"}}]}
    group = {"scope": {"name": "ledgerlens.desk"}, "spans": spans}
    return {"resourceSpans": [{"resource": resource, "scopeSpans": [group]}]}
