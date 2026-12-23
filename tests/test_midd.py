"""Public corpus checks use generated miniature token streams."""

import numpy as np

from ledgerlens.midd import Document, compare, corpus, features, fold, spans


def test_exact_boundaries_and_malformed_inside():
    truth = ["B-INV_NO", "I-INV_NO", "B-INV_NO", "O", "I-SUPP_G"]
    assert spans(truth) == {("INV_NO", 0, 2), ("INV_NO", 2, 3), ("SUPP_G", 4, 5)}
    found = ["B-INV_NO", "O", "B-INV_NO", "O", "O"]
    counts = compare(truth, found)
    assert counts["INV_NO"] == [1, 1, 1]
    assert counts["SUPP_G"] == [0, 0, 1]


def test_dedup_without_trusting_filename_or_extra_columns(tmp_path):
    for layout, name, word, tag in [
        (1, "a", "DOC", "B-INV_NO"),
        (1, "b", "doc", "B-INV_NO"),
        (2, "c", "same", "B-INV_NO"),
        (3, "d", "same", "O"),
        (4, "e", "bad", "?"),
    ]:
        folder = tmp_path / f"Layout{layout}"
        folder.mkdir(exist_ok=True)
        (folder / f"{name}.csv").write_text(f"Token,Tag,\n{word},{tag},\n")
    docs, audit = corpus(tmp_path)
    assert audit == {
        "files": 5,
        "duplicates": 1,
        "conflicting_files": 2,
        "invalid_tags": 1,
        "documents": 2,
    }
    assert [doc.tags for doc in docs] == [("B-INV_NO",), ("O",)]


def test_held_out_labels_never_enter_fit():
    docs = [Document(group, ("Invoice", "123"), ("O", "B-INV_NO")) for group in ("A", "B")]
    matrix = np.vstack([features(d.tokens)[1] for d in docs])
    assert fold(docs, matrix, np.array([0, 1, 0, 1]), "B") == fold(
        docs, matrix, np.array([0, 1, 4, 5]), "B"
    )


def test_control_balances_layouts_without_reordering():
    from ledgerlens.midd_control import assign

    docs = [Document(str(i // 8), (str(i),), ("O",)) for i in range(32)]
    control = assign(docs)
    assert [d.tokens for d in control] == [d.tokens for d in docs]
    for layout in range(4):
        subset = control[layout * 8 : (layout + 1) * 8]
        assert sorted(d.layout for d in subset) == sorted([f"Fold{i}" for i in range(1, 5)] * 2)
