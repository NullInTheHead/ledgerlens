"""Isolated decoder. The parent enforces the time limit and discards partial output."""

import json
import sys
from pathlib import Path
from statistics import mean

import pymupdf as pdf

from .extract import ingest, page_image


def write_evidence(folder: Path):
    blob = (folder / "original").read_bytes()
    document = ingest(blob)
    if not document.spans or len(document.spans) > 10_000:
        raise ValueError("empty or excessive text")
    (folder / "document.json").write_text(document.model_dump_json())
    metadata = []
    for n in range(document.pages):
        image = page_image(blob, n)
        image.save(folder / f"page-{n + 1}.png")
        spans = [s for s in document.spans if s.page == n]
        scores = [s.score for s in spans]
        metadata.append(
            {
                "page": n + 1,
                "size": list(image.size),
                "spans": len(scores),
                "mean_confidence": mean(scores) if scores else None,
                "below_0_8": mean(x < 0.8 for x in scores) if scores else None,
            }
        )
    if blob.startswith(b"%PDF"):
        with pdf.open(stream=blob, filetype="pdf") as doc:
            for page in doc:
                words = []
                for x, y, right, bottom, text, *_ in page.get_text("words"):
                    box = pdf.Rect(x, y, right, bottom) * page.rotation_matrix
                    words.append(
                        {
                            "text": text,
                            "box": [
                                value / (page.rect.width if index % 2 == 0 else page.rect.height)
                                for index, value in enumerate(box)
                            ],
                        }
                    )
                if words:
                    metadata[page.number]["text_words"] = words
    (folder / "pages.json").write_text(json.dumps(metadata, ensure_ascii=False))


if __name__ == "__main__":
    write_evidence(Path(sys.argv[1]))
