"""Read the text layer when possible and retain coordinates in page fractions."""

import functools
import io
import re
from datetime import date
from decimal import Decimal
from pathlib import Path
from statistics import mean

import numpy as np
import pymupdf as pdf
from PIL import Image, ImageOps
from pydantic import BaseModel
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.neighbors import KNeighborsClassifier

from .models import Invoice, Item
from .synthetic import LABELS, ALIASES, digest


class Span(BaseModel):
    page: int
    box: list[float]
    quote: str
    score: float = 1.0


class Document(BaseModel):
    spans: list[Span]
    pages: int
    mode: str
    quality: float
    sha: str


class Extraction(BaseModel):
    invoice: Invoice
    sources: dict[str, Span]
    conflicts: list[str]
    backend: str


@functools.cache
def reader():
    from rapidocr import RapidOCR

    return RapidOCR(
        params={
            "EngineConfig.onnxruntime.intra_op_num_threads": 2,
            "Global.log_level": "warning",
        }
    )


def ocr(image, page):
    result = reader()(np.asarray(image.convert("RGB")))
    if not result.txts:
        return []
    spans = []
    for text, box, score in zip(result.txts, result.boxes, result.scores):
        points = box / np.array(image.size)
        spans.append(
            Span(
                page=page, box=[*points.min(0), *points.max(0)], quote=text, score=score
            )
        )
    # OCR sees separate table cells. Join cells of item rows, but keep header columns separate.
    joined = []
    for anchor in [s for s in spans if s.quote.strip().lower() == "item"]:
        row = sorted(
            [s for s in spans if abs(sum(s.box[1::2]) - sum(anchor.box[1::2])) < 0.019],
            key=lambda s: s.box[0],
        )
        if len(row) >= 5:
            joined.append(
                Span(
                    page=page,
                    box=[anchor.box[0], anchor.box[1], row[-1].box[2], row[-1].box[3]],
                    quote=" ".join(s.quote for s in row),
                    score=min(s.score for s in row),
                )
            )
    return spans + joined


def page_image(blob, index=0):
    if blob.startswith(b"%PDF"):
        with pdf.open(stream=blob, filetype="pdf") as doc:
            page = doc[index]
            scale = min(2, 1600 / max(page.rect.width, page.rect.height))
            pix = page.get_pixmap(matrix=pdf.Matrix(scale, scale))
            return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    im = Image.open(io.BytesIO(blob), formats=["JPEG", "PNG"])
    if im.width * im.height > 12_000_000:
        raise ValueError("Image too large")
    return ImageOps.exif_transpose(im).convert("RGB")


def ingest(blob, cache=None):
    if not blob or len(blob) > 6_000_000:
        raise ValueError("Document size must be 1 B to 6 MB")
    key = digest(blob)
    if cache:
        cache.mkdir(parents=True, exist_ok=True)
        path = cache / (key + "-ppocr6-v1.json")
        if path.exists():
            return Document.model_validate_json(path.read_text())
    spans = []
    scanned = False
    pages = 1
    if blob.startswith(b"%PDF"):
        with pdf.open(stream=blob, filetype="pdf") as doc:
            pages = len(doc)
            if doc.needs_pass or pages < 1 or pages > 5:
                raise ValueError("Expected 1–5 unlocked pages")
            for p in doc:
                if not 0 < max(p.rect.width, p.rect.height) <= 3000:
                    raise ValueError("Oversize page")
                blocks = p.get_text("dict", flags=pdf.TEXTFLAGS_TEXT)["blocks"]
                if not blocks:
                    scanned = True
                    spans.extend(ocr(page_image(blob, p.number), p.number))
                for block in blocks:
                    for line in block.get("lines", []):
                        box = pdf.Rect(line["bbox"]) * p.rotation_matrix
                        text = "".join(s["text"] for s in line["spans"]).strip()
                        spans.append(
                            Span(
                                quote=text,
                                page=p.number,
                                box=[
                                    v / (p.rect.width if i % 2 == 0 else p.rect.height)
                                    for i, v in enumerate(box)
                                ],
                            )
                        )
    else:
        scanned = True
        spans = ocr(page_image(blob), 0)
    doc = Document(
        spans=spans,
        pages=pages,
        sha=key,
        mode="OCR" if scanned else "PDF",
        quality=mean(s.score for s in spans) if spans else 0,
    )
    if cache:
        path.write_text(doc.model_dump_json())
    return doc


def norm(label):
    return " ".join(re.findall("[a-z]+", label.lower()))


# Header supervision comes only from the three development layouts.
DEV = {
    norm(label): field
    for alias in ALIASES[:3]
    for field, label in (LABELS | alias).items()
}


@functools.cache
def train():
    from collections import Counter
    import json

    counts = Counter()
    for path in Path("data/dev").glob("*.json"):
        record = json.loads(path.read_text())
        if (
            record["defect"] is None
            and record["degradation"] == "clean"
            and record["layout"] < 3
        ):
            counts.update(
                (norm(label), field)
                for field, label in (LABELS | ALIASES[record["layout"]]).items()
                if record["invoice"][field] is not None
            )
    if not counts:
        raise ValueError("Generate the development set first")
    keys, values = zip(*counts)
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4))
    model = KNeighborsClassifier(n_neighbors=1, metric="cosine").fit(
        vec.fit_transform(keys), values
    )
    return vec, model


@functools.lru_cache(2048)
def field_of(label, backend):
    if backend == "rules":
        return DEV.get(label)
    vec, model = train()
    x = vec.transform([label])
    distance = model.kneighbors(x)[0][0, 0]
    if distance > 0.61:
        return None
    return str(model.predict(x)[0])


def paise(s):
    if not re.fullmatch(r"-?\d{1,10}(?:\.\d{1,2})?", s):
        raise ValueError(s)
    return int(Decimal(s) * 100)


def parse(field, value):
    if field == "issued":
        return date.fromisoformat(value)
    if field in ("subtotal", "cgst", "sgst", "igst", "rounding", "total"):
        return paise(value)
    return value


def extract(doc, backend="local"):
    data = {}
    sources = {}
    items = []
    conflicts = set()
    for span in doc.spans:
        text = span.quote.strip()
        if len(text) > 250:
            continue
        parts = text.split()
        if len(parts) == 8 and parts[0].lower() == "item" and parts[1] != "Description":
            try:
                _, desc, hsn, qty, price, discount, base, rate = parts
                items.append(
                    Item(
                        description=desc,
                        hsn=hsn,
                        qty=int(qty),
                        price=paise(price),
                        discount=paise(discount),
                        taxable=paise(base),
                        rate=int(rate),
                    )
                )
            except ValueError:
                conflicts.add("items")
        label, sep, value = text.replace("：", ":").partition(":")
        if not sep or not value.strip():
            continue
        field = field_of(norm(label), backend)
        if field:
            try:
                parsed = parse(field, value.strip())
            except ValueError:
                conflicts.add(field)
                continue
            if field in data and data[field] != parsed:
                conflicts.add(field)
            data[field] = parsed
            sources[field] = span
    return Extraction(
        invoice=Invoice(**data, items=items),
        sources=sources,
        conflicts=sorted(conflicts),
        backend=backend,
    )
