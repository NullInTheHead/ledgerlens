from ledgerlens.cord import coverage


def test_count_repeated_tokens_once_per_appearance():
    truth = {
        "valid_line": [{"words": [{"text": "A a"}, {"text": "100.50"}]}],
        "gt_parse": {"total": {"total_price": "100.50"}},
    }
    assert coverage(truth, ["A", "Rp.100.50"]) == {
        "annotated": 4,
        "matched": 3,
        "has_total": True,
        "total_seen": True,
    }
    assert not coverage(truth, ["100.501"])["total_seen"]
    assert not coverage(truth, [])["total_seen"]


def test_missing_total_does_not_match_text_without_digits():
    row = coverage({"valid_line": [], "gt_parse": {}}, ["ABC"])
    assert not row["has_total"] and not row["total_seen"]
