"""Deterministic fixtures. Ground truth is written separately from each document."""

import csv
import hashlib
import io
import json
import random
from datetime import date, timedelta
from pathlib import Path

import pymupdf as pdf
from num2words import num2words
from PIL import Image, ImageFilter

from .models import CONFIG, Invoice, Item, Label, Payment, check_digit, money, tax

NAMES = [
    "Banyan Paper",
    "Lotus Tools",
    "Amber Goods",
    "Kite Press",
    "Juniper Studio",
    "Pearl Works",
    "Delta Papers",
    "Palm Traders",
    "Violet Supply",
    "Lime Depot",
    "River Mill",
    "Olive Trading",
]
ITEMS = [
    "Binding",
    "Folders",
    "Clips",
    "Cartridges",
    "Notebooks",
    "Ink",
    "Markers",
    "Paper",
]
LABELS = {
    "number": "Invoice no",
    "issued": "Invoice date",
    "supplier": "Supplier",
    "gstin": "Supplier GSTIN",
    "buyer": "Buyer GSTIN",
    "place": "Place code",
    "subtotal": "Taxable value",
    "cgst": "CGST",
    "sgst": "SGST",
    "igst": "IGST",
    "rounding": "Round off",
    "total": "Grand total",
    "words": "In words",
}
ALIASES = [
    {},
    {
        "number": "Invoice ID",
        "supplier": "Supplier name",
        "subtotal": "Taxable subtotal",
    },
    {"issued": "Issue date", "total": "Invoice total", "words": "Amount in words"},
    {
        "number": "Invoice ref",
        "supplier": "Supplier name",
        "total": "Total INR",
        "issued": "Date issued",
    },
    {
        "number": "Invoice number",
        "subtotal": "Taxable total",
        "total": "Total due",
        "gstin": "GSTIN supplier",
    },
]


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def gstin(n):
    prefix = CONFIG["states"][n % 8] + "DEMOX" + str(1000 + n) + "Q1Z"
    return prefix + check_digit(prefix)


def generate(i, rng, split, history, defect=None):
    vendor = i % 6 + (6 if split == "test" else 0)
    state = gstin(vendor)[:2]
    place = state if rng.random() < 0.5 else gstin(vendor + 1)[:2]
    if defect == "D07":
        place = gstin(vendor + 1)[:2]
    items = []
    for _ in range(rng.choice([1, 2, 3, 4, 5, 8, 12, 20])):
        qty = rng.randint(1, 9)
        price = rng.randint(2000, 53000)
        discount = rng.choice([0, 100, 250])
        items.append(
            Item(
                description=rng.choice(ITEMS),
                hsn=str(rng.randint(1000, 9999)),
                qty=qty,
                price=price,
                discount=discount,
                taxable=price * qty - discount,
                rate=rng.choice(CONFIG["rates"]),
            )
        )
    base = sum(x.taxable for x in items)
    taxes = sum(tax(x.taxable, x.rate) for x in items)
    gst = taxes if state == place or defect == "D07" else 0
    total = ((base + taxes + 50) // 100) * 100
    inv = Invoice(
        number=f"INV-{2300 + i}",
        issued=date(2026, 4, 1) + timedelta(days=i),
        supplier=NAMES[vendor],
        gstin=gstin(vendor),
        buyer=gstin(50),
        place=place,
        items=items,
        subtotal=base,
        cgst=gst // 2,
        sgst=gst - gst // 2,
        igst=taxes - gst,
        rounding=total - base - taxes,
        total=total,
        words=num2words(total // 100, lang="en_IN") if i % 3 or defect == "D09" else None,
    )
    if defect == "D01":
        inv.total += 320
    if defect == "D02":
        inv.items[0].rate = 99
    if defect == "D03":
        inv.gstin = inv.gstin[:-1] + "!"
    if defect == "D04":
        inv.number = history[i - 6].invoice.number
    if defect == "D05":
        inv.gstin = None
    if defect == "D06":
        inv.items[0].qty += 1
    if defect == "D08":
        inv.issued = date(2034, 1, 1)
    if defect == "D09":
        inv.words = "five"
    if defect == "D10":
        inv.buyer = inv.gstin
    return inv


def render(inv, layout, extra="", hidden=False):
    doc = pdf.open()
    font = ["helv", "tiro", "cour", "helv", "cour"][layout]
    color = [
        (0.04, 0.32, 0.29),
        (0.21, 0.23, 0.53),
        (0.2, 0.2, 0.2),
        (0.13, 0.28, 0.49),
        (0.16, 0.16, 0.16),
    ][layout]
    labels = LABELS | ALIASES[layout]

    def line(field, x, y):
        value = getattr(inv, field)
        if value is not None:
            text = money(value) if isinstance(value, int) else str(value)
            page.insert_text(
                (x, y),
                f"{labels[field]}: {text}",
                fontsize=10,
                fontname=font,
                color=color if field == "total" else (0.1, 0.14, 0.2),
            )

    for start in range(0, len(inv.items), 12):
        page = doc.new_page(width=530, height=690)
        page.draw_rect((0, 0, 530, 8), fill=color, color=None)
        page.insert_text(
            (35, 50),
            "TAX INVOICE" if layout != 4 else "*** RECEIPT ***",
            fontsize=20,
            fontname="hebo",
            color=color,
        )
        page.insert_text((358, 46), "SYNTHETIC    /    INR", fontsize=10, color=color)
        if layout in (0, 3):
            page.draw_circle((490, 43), 9, color=color, width=3)
        two = layout in (1, 2, 3)
        for j, field in enumerate(list(LABELS)[:6]):
            line(
                field,
                35 + 240 * (j // 3 if two else 0),
                83 + 18 * (j % 3 if two else j),
            )
        y = 163 if two else 215
        page.draw_rect((32, y - 14, 497, y + 4), color=None, fill=(0.92, 0.94, 0.96))
        page.insert_text(
            (36, y),
            "Item   Description   HSN     Qty   Unit    Discount    Taxable     Rate %",
            fontsize=10,
            fontname="cour",
        )
        for item in inv.items[start : start + 12]:
            y += 19
            row = (
                f"Item   {item.description:<13} {item.hsn}    {item.qty:<3}   "
                f"{money(item.price):<8} {money(item.discount):<10}  "
                f"{money(item.taxable):<10}  {item.rate}"
            )
            page.insert_text((36, y), row, fontsize=10, fontname="cour")
            if layout == 2:
                page.draw_rect((32, y - 14, 497, y + 5), color=(0.8, 0.8, 0.8), width=0.5)
        if start + 12 >= len(inv.items):
            y += 32
            page.draw_line((35, y - 16), (495, y - 16), color=color)
            for field in list(LABELS)[6:]:
                line(field, 35 if field == "words" or layout == 4 else 292, y)
                y += 18
            if layout == 1:
                page.insert_text(
                    (48, y - 52),
                    "SAMPLE",
                    fontname="hebo",
                    color=(0.86, 0.42, 0.25),
                    fontsize=16,
                )
            if extra:
                page.insert_text(
                    (35, 630),
                    extra,
                    fontsize=9,
                    color=(1, 1, 1) if hidden else (0, 0, 0),
                )
        page.insert_text(
            (35, 660),
            f"For demonstration only     /     Page {start // 12 + 1}",
            fontsize=9,
            color=color,
        )
    return doc.tobytes(no_new_id=True, deflate=True)


def scan(blob, kind):
    pix = pdf.open(stream=blob, filetype="pdf")[0].get_pixmap(matrix=pdf.Matrix(1.9, 1.9))
    im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    if kind == "blur":
        im = im.filter(ImageFilter.GaussianBlur(1.1))
    if kind == "skew":
        im = im.rotate(2, fillcolor="white", resample=Image.Resampling.BICUBIC)
    if kind == "lowres":
        im = im.resize((600, 780))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=56)
    return out.getvalue()


def build(split, root=Path("data"), n=None, *, seed=None):
    if split not in ("dev", "test"):
        raise ValueError(split)
    default_seed = 709 if split == "dev" else 810
    rng = random.Random(default_seed if seed is None else seed)
    folder = root / split
    folder.mkdir(parents=True, exist_ok=True)
    labels = []
    bank = []
    for i in range(n or (120 if split == "dev" else 100)):
        defect = f"D{((i // 4 - 2) % 10) + 1:02}" if i >= 8 and i % 4 == 0 else None
        inv = generate(i, rng, split, labels, defect)
        layout = rng.choice([0, 1, 2] if split == "dev" else [3, 4])
        kind = (
            rng.choice(["lowres", "blur", "skew"])
            if i % 10 == 3 and len(inv.items) <= 12
            else "clean"
        )
        relation = rng.choice(["single"] * 10 + ["missing", "partial", "tds", "late", "ambiguous"])
        lab = Label(
            invoice=inv,
            layout=layout,
            defect=defect,
            degradation=kind,
            links=[],
            relation=relation,
        )
        labels.append(lab)
        if relation != "missing":
            amount = {"tds": inv.total * 98 // 100, "partial": inv.total // 2}.get(
                relation, inv.total
            )
            mode = rng.choice(["UPI", "NEFT", "IMPS", "RTGS", "CHEQUE"])
            day = inv.issued + timedelta(days=112 if relation == "late" else rng.randint(1, 55))
            name = inv.supplier[:7] if i % 7 == 0 else inv.supplier
            note = f"{mode}/{name}/" + ("" if i % 5 == 0 else inv.number)
            tx = Payment(ref=f"P{i:05}", day=day, paise=amount, narration=note)
            bank.append(tx)
            lab.links.append(tx.ref)
            if relation == "ambiguous":
                bank.append(tx.model_copy(update={"ref": f"X{i:05}"}))
        for j in range(3):
            bank.append(
                Payment(
                    ref=f"N{i:05}-{j}",
                    day=date(2026, 4, 1) + timedelta(days=rng.randint(0, 180)),
                    paise=rng.randint(100, 300000),
                    narration="NEFT/Other",
                )
            )
    # Group two same-supplier, clean invoices per split.
    for i in range(6, len(labels)):
        a, b = labels[i - 6], labels[i]
        if a.relation == b.relation == "single" and not (a.defect or b.defect):
            bank = [t for t in bank if t.ref not in a.links + b.links]
            bank.append(
                Payment(
                    ref="BATCH",
                    day=b.invoice.issued + timedelta(days=2),
                    paise=a.invoice.total + b.invoice.total,
                    narration="NEFT/" + a.invoice.supplier,
                )
            )
            a.links = b.links = ["BATCH"]
            a.relation = b.relation = "grouped"
            break
    manifest = {}
    for i, lab in enumerate(labels):
        blob = render(lab.invoice, lab.layout)
        ext = "pdf"
        if lab.degradation != "clean":
            blob = scan(blob, lab.degradation)
            ext = "jpg"
        name = f"{i:03}.{ext}"
        (folder / name).write_bytes(blob)
        label = lab.model_dump_json(indent=2)
        (folder / f"{i:03}.json").write_text(label)
        manifest[name] = [digest(blob), digest(label.encode())]
    rng.shuffle(bank)
    with (folder / "bank.csv").open("w") as f:
        writer = csv.DictWriter(f, fieldnames=list(Payment.model_fields))
        writer.writeheader()
        writer.writerows(p.model_dump() for p in bank)
    manifest["bank.csv"] = digest((folder / "bank.csv").read_bytes())
    return manifest


if __name__ == "__main__":
    for split in ["dev", "test"]:
        manifest = build(split)
        path = Path(f"docs/{split}.json")
        if path.exists() and json.loads(path.read_text()) != manifest:
            raise RuntimeError("Dataset differs from frozen manifest")
        if not path.exists():
            path.write_text(json.dumps(manifest, indent=2) + "\n")
