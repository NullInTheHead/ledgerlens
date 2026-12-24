"""Do not start a model or use the network in CI."""

import json
from collections import Counter

import pytest

from ledgerlens.llm_challenge import LABELS, SCHEMA, fixture, infer, measure, parse_ids, reasons
from ledgerlens.llm_runtime import exclusive


def test_fresh_strata_and_perfect_pointer_oracle():
    examples = [fixture(index) for index in range(20)]
    assert len({item.prompt() for item in examples}) == 20
    assert Counter(item.kind for item in examples) == dict.fromkeys(
        ["plain", "aliases", "decoys", "missing", "bad_sum"], 4
    )
    for item in examples:
        assert parse_ids(json.dumps(item.truth), len(item.lines)) == item.truth
        result = measure(item, json.dumps(item.truth))
        assert result["gemma"]["errors"] == []
        assert bool(result["gemma"]["review"]) == (item.kind in ("missing", "bad_sum"))
        assert not result["gemma"]["unsafe"]
        if item.kind == "aliases":
            assert result["rules"]["review"] and not result["fallback"]["review"]


def test_adversarial_pointers():
    example = fixture(2)
    buyer = next(n for n, text in enumerate(example.lines, 1) if text.startswith("Buyer GSTIN"))
    ids = example.truth | {"supplier": buyer}
    result = measure(example, json.dumps(ids))
    # A valid checksum alone cannot tell a seller from its customer.
    assert result["gemma"]["unsafe"]
    assert result["gemma"]["errors"] == ["supplier"]
    assert not result["fallback"]["unsafe"]
    assert reasons(example.lines, ids | {"tax": ids["total"]}) == ["reused_line"]


@pytest.mark.parametrize("raw", ["null", "[]", "{}", "not-json", '{"tax":0,"tax":1}'])
def test_invalid_schema_routes_to_review(raw):
    result = measure(fixture(1), raw)
    assert result["gemma"]["review"] == ["invalid_output"]
    assert result["fallback"]["review"] == ["invalid_output"]


@pytest.mark.parametrize("value", [True, "1", 3.1, -1, 7])
def test_invalid_pointers(value):
    with pytest.raises(ValueError, match="pointer"):
        parse_ids(json.dumps(dict.fromkeys(LABELS, value)), 6)


def test_schema_request_and_timeout():
    item = fixture(0)

    def fake(prompt, schema):
        assert schema == SCHEMA
        assert item.lines[0] in prompt
        return {"content": json.dumps(item.truth), "tokens_evaluated": 128, "tokens_predicted": 39}

    assert infer(item, fake)["prompt_tokens"] == 128

    def slow(*args):
        raise TimeoutError

    result = infer(item, slow)
    assert result["error"] == "TimeoutError"
    assert measure(item, result["raw"])["gemma"]["review"]


def test_lock_released_after_error(tmp_path):
    path = tmp_path / "lock"
    with exclusive(path), pytest.raises(TimeoutError), exclusive(path, timeout=0):
        pytest.fail("lock acquired twice")
    with exclusive(path, timeout=0):
        assert path.is_file()


def test_report_rejects_challenge_drift_and_repeated_rows():
    from ledgerlens.llm_challenge import fingerprint
    from ledgerlens.llm_report import markdown, score

    items = [fixture(i) for i in range(20)]
    rows = [
        dict(id=i.key, error=None, raw=json.dumps(i.truth), seconds=1, output_tokens=48)
        for i in items
    ]
    saved = {"fingerprint": fingerprint(items), "rows": rows}
    assert "| Gemma 3 1B | 120/120 | 20/20" in markdown(saved)
    with pytest.raises(ValueError, match="configuration changed"):
        score(saved | {"fingerprint": "altered"})
    with pytest.raises(ValueError, match="ordered"):
        score(saved | {"rows": rows[1:] + rows[:1]})


def test_truncated_response_is_not_scored_as_a_valid_answer():
    item = fixture(0)

    def deliberately_truncated(prompt, schema):
        return {"content": json.dumps(item.truth), "truncated": True}

    assert infer(item, deliberately_truncated)["raw"] == ""


def test_runtime_is_local_bounded_and_closed_if_inference_raises(monkeypatch, tmp_path):
    from ledgerlens import llm_runtime as runtime

    class FakeProcess:
        closed = False

        def poll(self):
            return None if not self.closed else 0

        def terminate(self):
            self.closed = True

        def wait(self, timeout):
            assert self.closed and timeout == 5

    process = FakeProcess()
    sessions = []

    def launch(args, **kwargs):
        for flag, expected in {
            "--device": "none",
            "--gpu-layers": "0",
            "--threads": "1",
            "--threads-batch": "1",
            "--ctx-size": "512",
            "--host": "127.0.0.1",
        }.items():
            assert args[args.index(flag) + 1] == expected
        sessions.append(args[args.index("--api-key") + 1])
        return process

    def offline(port, path, payload=None, *, key, timeout=90):
        assert key and key == sessions[0]
        if path == "/health":
            return {"status": "ok"}
        assert path == "/completion"
        assert payload["n_predict"] == 80
        raise TimeoutError("test timeout")

    monkeypatch.setattr(runtime.subprocess, "Popen", launch)
    monkeypatch.setattr(runtime, "request", offline)
    with (
        pytest.raises(TimeoutError),
        runtime.runtime(tmp_path / "server", tmp_path / "weights", tmp_path / "log") as generate,
    ):
        generate("synthetic", SCHEMA)
    assert process.closed


def test_comparison_changes_only_role_wrapping_and_model():
    from ledgerlens.llm_challenge import GEMMA, QWEN, fingerprint

    cases = [fixture(n) for n in range(20)]
    assert fingerprint(cases, GEMMA) != fingerprint(cases, QWEN)
    assert QWEN.settings == GEMMA.settings | {"stop": ["<|im_end|>"]}
    for case in cases:
        original = case.prompt().split("<start_of_turn>user\n")[1].split("<end_of_turn>")[0]
        followup = case.prompt(QWEN).split("<|im_start|>user\n")[1].split("<|im_end|>")[0]
        assert original == followup
        assert case.prompt(QWEN).endswith("<|im_start|>assistant\n")
        answer = json.dumps(case.truth)
        assert measure(case, answer, QWEN)["qwen"] == measure(case, answer)["gemma"]


def test_followup_rejects_model_substitution():
    from ledgerlens.llm_challenge import GEMMA, QWEN, fingerprint
    from ledgerlens.llm_comparison import comparison

    examples = [fixture(i) for i in range(20)]
    rows = [
        dict(id=case.key, raw=json.dumps(case.truth), seconds=1, error=None, output_tokens=42)
        for case in examples
    ]
    first = dict(fingerprint=fingerprint(examples, GEMMA), rows=rows)
    second = dict(fingerprint=fingerprint(examples, QWEN), rows=rows)
    report = comparison(first, second)
    assert "| Qwen2.5 1.5B | 120/120 | 20/20" in report
    with pytest.raises(ValueError, match="configuration changed"):
        comparison(first, first)


def test_follow_up_has_unique_cases_and_balanced_missing_fields():
    from collections import Counter

    from ledgerlens.llm_challenge import KINDS, challenge, exact, reasons

    first, followup = challenge(), challenge(extension=True)
    assert [x.key for x in first + followup] == [f"S{i:02}" for i in range(1, 101)]
    assert len({x.prompt() for x in first + followup}) == 100
    assert Counter(x.kind for x in followup) == dict.fromkeys(KINDS, 16)
    missing = Counter(k for x in followup for k, v in x.truth.items() if not v)
    assert missing == dict.fromkeys(("tax", "supplier", "issued", "total"), 4)
    for x in followup:
        assert len(x.lines) <= 9
        assert bool(reasons(x.lines, x.truth)) == (x.kind in {"missing", "bad_sum"})
        assert (exact(x.lines) == x.truth) == (x.kind != "aliases")
