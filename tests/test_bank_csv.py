from datetime import date

import pytest

from ledgerlens.bank_csv import StatementError, statement


@pytest.mark.parametrize(
    "kind,text",
    [
        ("normalized", "ref,day,paise,narration,direction\nS,2026-04-03,12345,Demo,DR"),
        ("split", "Reference,Date,Debit,Credit,Narration\nS,03-04-2026,123.45,,Demo"),
        (
            "typed",
            "Transaction ID,Transaction Date,Type,Amount,Description\n"
            "S,2026-04-03,debit,123.45,Demo",
        ),
    ],
)
def test_adapters_agree(kind, text):
    style, rows = statement(text.encode("utf-8-sig"))
    assert style == kind
    assert len(rows) == 1
    assert rows[0].model_dump() == dict(
        ref="S", day=date(2026, 4, 3), paise=12345, direction="debit", narration="Demo"
    )


def test_quoted_commas_and_credit():
    text = 'reference,date,debit,credit,narration\nx,17-04-2026,,0.01,"memo, only"'
    _, rows = statement(text.encode())
    assert rows[0].direction == "credit" and rows[0].paise == 1
    assert rows[0].narration == "memo, only"


@pytest.mark.parametrize(
    "row,code",
    [
        ("X,03-04-2026,10,2,text", "expected_one_amount"),
        ("X,03-04-2026,,,text", "expected_one_amount"),
        ("X,03/04/2026,,1,text", "invalid_statement_date"),
        ("X,31-02-2026,,1,text", "invalid_statement_date"),
        ("X,03-04-2026,,1.004,text", "invalid_inr"),
        ("X,03-04-2026,0,,text", "nonpositive_amount"),
        ("X,03-04-2026,-1,,text", "invalid_inr"),
        ("X,03-04-2026,1e2,,text", "invalid_inr"),
        ("X,03-04-2026,1,,text,extra", "wrong_column_count"),
        ("X,03-04-2026,1,,text\nX,03-04-2026,1,,again", "duplicate_reference"),
    ],
)
def test_reject_entire_statement_without_echoing_bad_values(row, code):
    text = "Reference,Date,Debit,Credit,Narration\nsafe,03-04-2026,1,,ok\n" + row
    with pytest.raises(StatementError) as exc:
        statement(text.encode())
    assert str(exc.value) == code
