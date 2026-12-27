"""Turn a PDF into page elements (text lines and table rows) without losing where they came from.

Every element keeps its page number and its rectangle on the page, so the interface can later
draw a highlight on the real page instead of asking the reader to trust a quotation.
"""

from __future__ import annotations

import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import pymupdf

if hasattr(pymupdf, "no_recommend_layout"):
    pymupdf.no_recommend_layout()          # silence an advert printed by find_tables()

from ..errors import DocumentError

MARGIN = 0.10          # top and bottom share of the page where running headers live
REPEAT_SHARE = 0.40    # a margin line on this share of pages is a running header
BULLETS = "\uf0b7\u2022\u25cf\u25aa\uf0a7\uf06f"

Box = tuple[float, float, float, float]


@dataclass
class Element:
    kind: str                       # "text" | "heading" | "row"
    text: str
    box: Box
    course: str | None = None       # set on the element that opens a new course


@dataclass
class Page:
    number: int                     # 1-based position in the PDF file
    printed: str | None             # number printed on the page, if any
    height: float = 842.0
    elements: list[Element] = field(default_factory=list)


def clean(text: str) -> str:
    text = text.replace("\u00ad", "").replace("\u200b", "").replace("\xa0", " ")
    text = re.sub(f"[{BULLETS}]", "-", text)
    return re.sub(r"\s+", " ", text).strip()


def _row_text(cells: list[str], header: list[str] | None) -> str:
    """One table row as a self-describing line, so a row still makes sense on its own."""
    if header:
        parts = []
        for name, value in zip(header, cells):
            if not value:
                continue
            if re.fullmatch(r"s\.? ?no\.?", name, re.I):
                if not re.fullmatch(r"[\d .]+", value):
                    parts.append(value)            # "TOTAL" and notes sit in the serial-number column
                continue
            parts.append(f"{name}: {value}" if name else value)
        return " | ".join(parts)
    return " | ".join(c for c in cells if c)


def _table_elements(table, previous_header: list[str] | None) -> tuple[list[Element], list[str] | None]:
    rows = [[clean(c or "") for c in row] for row in table.extract()]
    boxes = [tuple(row.bbox) for row in table.rows]
    rows_boxes = [(r, b) for r, b in zip(rows, boxes) if any(r)]
    if not rows_boxes:
        return [], None

    # "Course Code : PC208" style blocks: the middle column is only a colon.
    if len(rows_boxes[0][0]) == 3 and sum(r[1] == ":" for r, _ in rows_boxes) >= len(rows_boxes) - 1:
        facts = {r[0].lower(): r[2] for r, _ in rows_boxes}
        code, title = facts.get("course code", ""), facts.get("course title", "")
        course = None
        if title:
            course = title if not code or "XX" in code else f"{code} {title}"
        out = [Element("row", f"{r[0]}: {r[2]}" if r[1] == ":" else " ".join(filter(None, r)), b)
               for r, b in rows_boxes]
        out[0].course = course
        return out, None

    # The same information laid out as an ordinary label/value table.
    labels = {r[0].lower(): next((c for c in r[1:] if c), "") for r, _ in rows_boxes}
    if "course title" in labels and "course code" in labels:
        code = labels["course code"].split(" or ")[-1]
        out = [Element("row", ": ".join([r[0], " ".join(c for c in r[1:] if c)]) if r[0].isascii() and not r[0].isdigit()
                       else " ".join(c for c in r if c), b) for r, b in rows_boxes]
        out[0].course = f"{code} {labels['course title']}"
        return out, None

    first = rows_boxes[0][0]
    names = [re.sub(r"(?<=no\.)[ \d]+$", "", c, flags=re.I) for c in first]
    has_header = sum(bool(c) for c in names) >= 2 and not any(re.search(r"\d", c) for c in names)
    if has_header:
        header, body = names, rows_boxes[1:]
    elif previous_header and len(previous_header) == len(first) and re.fullmatch(r"\d+\.?", first[0]):
        header, body = previous_header, rows_boxes     # table continued from the page before
    else:
        header, body = None, rows_boxes
    out = [Element("row", text, b) for r, b in body if (text := _row_text(r, header))]
    return out, header


def _inside(box: Box, areas: list[Box]) -> bool:
    x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return any(a[0] - 2 <= x <= a[2] + 2 and a[1] - 2 <= y <= a[3] + 2 for a in areas)


def _read_page(page, header: list[str] | None) -> tuple[dict, list[str] | None]:
    tables, areas = [], []
    for table in page.find_tables().tables:
        found, header = _table_elements(table, header)
        if found:
            tables.extend(found)
            areas.append(tuple(table.bbox))
    lines = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            spans = [s for s in line["spans"] if s["text"].strip()]
            text = clean("".join(s["text"] for s in line["spans"]))
            if not text or _inside(line["bbox"], areas):
                continue
            size = max(s["size"] for s in spans)
            bold = all(s["flags"] & 16 or "bold" in s["font"].lower() for s in spans)
            lines.append((text, tuple(line["bbox"]), size, bold))
    return {"lines": lines, "tables": tables, "height": page.rect.height}, header


def _read_range(args: tuple[str, int, int]) -> list[tuple[int, dict]]:
    path, start, stop = args
    out = []
    with pymupdf.open(path) as document:
        header = None
        if start > 0:                          # a table may continue from the previous page
            _, header = _read_page(document[start - 1], None)
        for i in range(start, stop):
            raw, header = _read_page(document[i], header)
            out.append((i, raw))
    return out


def open_document(path: Path):
    """Open and validate a PDF, turning library errors into messages people can act on."""
    if not path.exists():
        raise DocumentError(f"The document {path.name} was not found. Add a PDF and try again.")
    try:
        document = pymupdf.open(path)
    except Exception as error:
        raise DocumentError(f"{path.name} could not be opened. The file looks damaged or is not a PDF.") from error
    if not document.is_pdf:
        document.close()
        raise DocumentError(f"{path.name} is not a PDF file.")
    if document.needs_pass:
        document.close()
        raise DocumentError(f"{path.name} is password protected. Remove the password first.")
    if document.page_count == 0:
        document.close()
        raise DocumentError(f"{path.name} has no pages.")
    return document


def _merge_same_line(lines: list) -> list:
    """Join fragments that sit on one visual line (justified text is often split)."""
    merged: list = []
    for text, box, size, bold in sorted(lines, key=lambda l: (round((l[1][1] + l[1][3]) / 2), l[1][0])):
        if merged:
            last_text, last, last_size, last_bold = merged[-1]
            same_line = abs(last[1] - box[1]) < 3 and abs(last[3] - box[3]) < 4 and box[0] >= last[2] - 2
            if same_line:
                merged[-1] = (f"{last_text} {text}",
                              (last[0], min(last[1], box[1]), box[2], max(last[3], box[3])),
                              max(last_size, size), last_bold and bold)
                continue
        merged.append((text, box, size, bold))
    return merged


def extract_pages(path: Path, workers: int = 4,
                  progress: Callable[[int, int], None] | None = None) -> list[Page]:
    with open_document(path) as document:
        count = document.page_count
        if not any(page.get_text().strip() for page in document):
            raise DocumentError(f"{path.name} contains no readable text. It is probably a scan and needs OCR first.")

    step = max(8, count // (workers * 3) + 1)
    ranges = [(str(path), a, min(a + step, count)) for a in range(0, count, step)]
    raw: dict[int, dict] = {}
    if len(ranges) == 1 or workers <= 1:
        for item in ranges:
            raw.update(_read_range(item))
            if progress:
                progress(len(raw), count)
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for part in pool.map(_read_range, ranges):
                raw.update(part)
                if progress:
                    progress(len(raw), count)

    # Find running headers and page numbers in the page margins.
    seen: Counter = Counter()
    for data in raw.values():
        h = data["height"]
        margin = {re.sub(r"\d+", "#", t) for t, b, *_ in data["lines"] if b[3] < h * MARGIN or b[1] > h * (1 - MARGIN)}
        seen.update(margin)
    limit = max(3, REPEAT_SHARE * count)
    running = {t for t, n in seen.items() if n >= limit}

    sizes: Counter = Counter()
    for data in raw.values():
        for text, _, size, _ in data["lines"]:
            sizes[round(size)] += len(text)
    body = sizes.most_common(1)[0][0] if sizes else 11

    pages = []
    for i in range(count):
        data, h = raw[i], raw[i]["height"]
        printed, kept = None, []
        for line in data["lines"]:
            text, box = line[0], line[1]
            in_margin = box[3] < h * MARGIN or box[1] > h * (1 - MARGIN)
            if in_margin and re.fullmatch(r"\d{1,4}", text):
                printed = printed or text
                continue
            if in_margin and re.sub(r"\d+", "#", text) in running:
                continue
            kept.append(line)
        elements = []
        for text, box, size, bold in _merge_same_line(kept):
            if re.fullmatch(r"[*\s_=-]+", text):
                continue
            heading = len(text) <= 90 and (bold or size >= body + 1.5) and not text.startswith("-")
            elements.append(Element("heading" if heading else "text", text, box))
        elements += data["tables"]
        elements.sort(key=lambda e: (round((e.box[1] + e.box[3]) / 2), e.box[0]))
        pages.append(Page(i + 1, printed, h, elements))
    return pages
