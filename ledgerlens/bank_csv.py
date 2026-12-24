"""Strict adapters for the demo's normalized CSV and two INR export formats."""

import csv
import io
import re
from datetime import datetime
from decimal import Decimal

from .models import Payment

MAX_ROWS = 2_000
FORMATS = {
    frozenset({"ref", "day", "paise", "narration", "direction"}): "normalized",
    frozenset({"reference", "date", "debit", "credit", "narration"}): "split",
    frozenset({"transaction id", "transaction date", "type", "amount", "description"}): "typed",
}
DIRECTIONS = {"dr": "debit", "cr": "credit", "debit": "debit", "credit": "credit"}


class StatementError(ValueError):
    """Only expose fixed codes, never a transaction or source path."""


def _amount(value, *, paise=False):
    if paise:
        if not re.fullmatch(r"[0-9]{1,12}", value):
            raise StatementError("invalid_integer_paise")
        amount = int(value)
    else:
        if not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,2})?", value):
            raise StatementError("invalid_inr")
        amount = int(Decimal(value) * 100)
    if amount <= 0:
        raise StatementError("nonpositive_amount")
    return amount


def _payment(row, style):
    if style == "split":
        reference, day, note = row["reference"], row["date"], row["narration"]
        if bool(row["debit"]) == bool(row["credit"]):
            raise StatementError("expected_one_amount")
        direction = "debit" if row["debit"] else "credit"
        amount = _amount(row[direction])
    elif style == "typed":
        reference, day, note = row["transaction id"], row["transaction date"], row["description"]
        direction = DIRECTIONS.get(row["type"].casefold())
        amount = _amount(row["amount"])
    else:
        reference, day, note = row["ref"], row["day"], row["narration"]
        direction = DIRECTIONS.get(row["direction"].casefold())
        amount = _amount(row["paise"], paise=True)

    if not direction:
        raise StatementError("invalid_direction")
    if not reference or not note or len(reference) > 80 or len(note) > 500:
        raise StatementError("invalid_reference_or_note")
    if not reference.isprintable() or not note.isprintable():
        raise StatementError("control_in_statement")
    fmt = "%d-%m-%Y" if style == "split" else "%Y-%m-%d"
    try:
        parsed = datetime.strptime(day, fmt).date()
    except ValueError:
        raise StatementError("invalid_statement_date") from None
    if parsed.strftime(fmt) != day:
        raise StatementError("invalid_statement_date")
    return Payment(ref=reference, day=parsed, paise=amount, direction=direction, narration=note)


def statement(blob: bytes) -> tuple[str, list[Payment]]:
    """Identify by complete header set. Fail the statement atomically on any bad row."""
    if any(len(line) > 4096 for line in io.BytesIO(blob)):
        raise StatementError("statement_line_too_long")
    try:
        rows = csv.reader(io.StringIO(blob.decode("utf-8-sig"), newline=""), strict=True)
        headers = [h.strip().casefold() for h in next(rows, [])]
        style = FORMATS.get(frozenset(headers))
        if style is None or len(set(headers)) != len(headers):
            raise StatementError("unsupported_header")
        payments = {}
        for values in rows:
            if not values:
                continue
            if len(payments) >= MAX_ROWS:
                raise StatementError("too_many_transactions")
            if len(values) != len(headers):
                raise StatementError("wrong_column_count")
            row = dict(zip(headers, (s.strip() for s in values), strict=True))
            payment = _payment(row, style)
            if payment.ref in payments:
                raise StatementError("duplicate_reference")
            payments[payment.ref] = payment
        if not payments:
            raise StatementError("empty_statement")
        return style, list(payments.values())
    except (UnicodeDecodeError, csv.Error):
        raise StatementError("unreadable_csv") from None
