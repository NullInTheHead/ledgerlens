"""A collector is never needed. CI also checks the official OTLP message schema."""

import base64
import json
import re

import pytest
from fastapi.testclient import TestClient

from ledgerlens import otlp, web
from ledgerlens.tracing import Trace


def example():
    return Trace.model_validate(
        {
            "trace_id": "a" * 32,
            "root_id": "b" * 16,
            "elapsed_us": 1000,
            "spans": [
                {
                    "span_id": f"{n + 100:016x}",
                    "name": stage,
                    "offset_us": n * 100,
                    "duration_us": 30,
                }
                for n, stage in enumerate(otlp.STAGES)
            ],
        }
    )


def spans(payload):
    return payload["resourceSpans"][0]["scopeSpans"][0]["spans"]


def test_parentage_rebase_and_duration(monkeypatch):
    clock = 1_798_000_000_000_000_000
    monkeypatch.setattr(otlp, "time_ns", lambda: clock)
    trace = example()
    root, *children = spans(otlp.export_request(trace))
    assert len(children) == 8 and "parentSpanId" not in root
    assert int(root["endTimeUnixNano"]) == clock
    start = clock - 1_000_000
    assert int(root["startTimeUnixNano"]) == start
    for saved, child in zip(trace.spans, children, strict=True):
        assert child["traceId"] == root["traceId"] and child["parentSpanId"] == root["spanId"]
        assert child["name"] == "ledgerlens." + saved.name
        begin = int(child["startTimeUnixNano"])
        assert begin == start + saved.offset_us * 1000
        assert int(child["endTimeUnixNano"]) - begin == saved.duration_us * 1000
    assert len({s["spanId"] for s in [root, *children]}) == 9


def test_schema_roundtrip_against_opentelemetry():
    pytest.importorskip("opentelemetry.proto")
    from google.protobuf.json_format import ParseDict
    from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest

    payload = otlp.export_request(example())
    for span in spans(payload):
        assert type(span["kind"]) is int and span["kind"] == 1
        for stamp in ("startTimeUnixNano", "endTimeUnixNano"):
            assert re.fullmatch("[0-9]+", span[stamp])
        for field in ("traceId", "spanId", "parentSpanId"):
            if field not in span:
                continue
            # Generic ProtoJSON uses base64 bytes. OTLP/JSON instead requires hex IDs.
            size = 32 if field == "traceId" else 16
            value = span[field]
            assert re.fullmatch(r"[0-9a-f]+", value) and len(value) == size and int(value, 16)
            span[field] = base64.b64encode(bytes.fromhex(value)).decode("ascii")
    request = ParseDict(payload, ExportTraceServiceRequest())
    restored = ExportTraceServiceRequest.FromString(request.SerializeToString())
    assert request == restored
    assert len(restored.resource_spans[0].scope_spans[0].spans) == 9


@pytest.mark.parametrize("problem", ["missing", "overlap", "out_of_bounds", "secret_name", "epoch"])
def test_invalid_timings_and_stages_are_rejected(problem):
    trace = example()
    if problem == "missing":
        trace.spans.pop()
    if problem == "overlap":
        trace.spans[1].offset_us = 1
    if problem == "out_of_bounds":
        trace.spans[-1].duration_us = 99999
    if problem == "secret_name":
        trace.spans[0].name = "secret"
    if problem == "epoch":
        trace.elapsed_us = 2**64
    with pytest.raises(ValueError):
        otlp.export_request(trace)


def test_download_ignores_header_and_evidence_identifiers(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "DB", tmp_path / "desk.sqlite")
    trace = example()
    row = {
        "run": {"origin": "upload", "git": "private-revision"},
        "result": {"sources": {"number": {"quote": "private-quote"}}, "conflicts": []},
        "mode": "PDF",
        "pages": 1,
        "findings": [],
        "proposal": {"status": "NO_MATCH", "candidates": []},
        "decision": "REVIEW",
        "reasons": ["R_NO_MATCH"],
        "seconds": 0.001,
        "trace": trace.model_dump(),
    }
    with web.db() as con:
        con.executescript((web.ROOT / "schema.sql").read_text())
        con.execute(
            "INSERT INTO documents(sha,path,evidence) VALUES(?,?,?)",
            ("private-key", "private-path", json.dumps(row)),
        )
        web.event(con, 1, "private-actor", "Approved", {"seconds": 45})
        row.pop("trace")
        con.execute(
            "INSERT INTO documents(sha,path,evidence) VALUES(?,?,?)",
            ("legacy-key", "legacy-path", json.dumps(row)),
        )
    headers = {
        "traceparent": "00-" + "c" * 32 + "-" + "d" * 16 + "-01",
        "baggage": "id=private-request",
        "tracestate": "id=private-state",
    }
    with TestClient(web.app) as api:
        response = api.get("/trace/1/otlp", headers=headers)
        assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
        assert "ledgerlens-otlp.json" in response.headers["Content-Disposition"]
        assert api.get("/trace/2/otlp").status_code == 409
        assert api.get("/trace/3/otlp").status_code == 404
        second = api.get("/trace/1/otlp").json()
    first = response.json()
    assert spans(first)[0]["traceId"] != spans(second)[0]["traceId"]
    assert {s["spanId"] for s in spans(first)}.isdisjoint({s["spanId"] for s in spans(second)})
    for secret in [
        "private",
        "Approved",
        "REVIEW",
        "NO_MATCH",
        "c" * 32,
        "d" * 16,
        trace.trace_id,
        trace.root_id,
        *(s.span_id for s in trace.spans),
    ]:
        assert secret not in response.text
