import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, Field

CONFIG = json.loads(Path(__file__).with_name("policy.json").read_text())
ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def check_digit(prefix):
    total = 0
    for index, char in enumerate(prefix):
        product = ALPHABET.index(char) * (1 + index % 2)
        total += sum(divmod(product, 36))
    return ALPHABET[-total % 36]


def money(paise):
    return format(Decimal(paise) / 100, ".2f")


def tax(amount, rate):
    return (amount * rate + 50) // 100


class Item(BaseModel):
    description: str
    hsn: str
    qty: int
    price: int
    discount: int
    taxable: int
    rate: int


class Invoice(BaseModel):
    version: str = "1.0"
    number: str | None = None
    issued: date | None = None
    supplier: str | None = None
    gstin: str | None = None
    buyer: str | None = None
    place: str | None = None
    items: list[Item] = Field(default_factory=list)
    subtotal: int | None = None
    cgst: int | None = None
    sgst: int | None = None
    igst: int | None = None
    rounding: int | None = None
    total: int | None = None
    words: str | None = None
    currency: str = "INR"

    @property
    def taxes(self):
        amounts = (self.cgst, self.sgst, self.igst)
        return None if None in amounts else sum(amounts)

    def critical(self):
        return dict(
            number=self.number,
            issued=self.issued,
            gstin=self.gstin,
            total=self.total,
            taxes=self.taxes,
        )


class Payment(BaseModel):
    ref: str
    day: date
    paise: int
    narration: str
    direction: str = "debit"


class Label(BaseModel):
    invoice: Invoice
    layout: int
    defect: str | None
    degradation: str
    links: list[str]
    relation: str
