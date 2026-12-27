"""Group page elements into passages for retrieval.

Two rules matter more than the exact size:
* a passage never crosses a page, so it always has exactly one true page number;
* a passage never crosses a course, so its section label is always correct.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field

from .extract import Element, Page

MIN_CHARS = 25


@dataclass
class Chunk:
    id: str
    document: str
    page: int
    printed_page: str | None
    section: str
    text: str
    lines: list[list] = field(default_factory=list)      # [text, x0, y0, x1, y1]
    page_height: float = 842.0
    also_on_pages: list[int] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _is_major(text: str, in_course: bool) -> bool:
    """Does this heading open a new part of the document (and not just a part of the current course)?"""
    if re.match(r"(appendix|chapter|part|semester)\b", text, re.I) or re.search(r"\[[A-Z]{2,3}\]$", text):
        return True
    letters = re.sub(r"[^A-Za-z]", "", text)
    return not in_course and len(letters) >= 6 and letters.isupper() and not text.endswith(":")


def _join(elements: list[Element]) -> str:
    out = ""
    for i, e in enumerate(elements):
        new_line = e.kind != "text" or (i and elements[i - 1].kind != "text") or re.match(
            r"(-|\d+[.)]|[a-z][.)]|\(?[ivx]+\)|Module|Unit|Course )", e.text)
        out += ("\n" if new_line else " ") * bool(out) + e.text
    return out


def _fingerprint(text: str) -> str:
    return hashlib.sha1(re.sub(r"\W+", " ", text.lower()).strip().encode()).hexdigest()


def chunk_pages(pages: list[Page], document: str, size: int = 900, overlap: int = 150) -> list[Chunk]:
    chunks: list[Chunk] = []
    major, course = "", ""

    def section() -> str:
        return " › ".join(x for x in (major, course) if x)

    for page in pages:
        buffer: list[Element] = []
        carried = 0                              # how many leading elements are only overlap

        def flush(keep_overlap: bool) -> None:
            nonlocal buffer, carried
            fresh = buffer[carried:]
            text = _join(buffer)
            if fresh and any(e.kind != "heading" for e in fresh) and len(text) >= MIN_CHARS:
                chunks.append(Chunk(
                    id=f"p{page.number:03d}-{sum(c.page == page.number for c in chunks) + 1:02d}",
                    document=document, page=page.number, printed_page=page.printed,
                    section=section(), text=text, page_height=round(page.height, 1),
                    lines=[[e.text, *(round(v, 1) for v in e.box)] for e in buffer]))
            tail: list[Element] = []
            if keep_overlap:
                total = 0
                for e in reversed(buffer):
                    total += len(e.text) + 1
                    if total > overlap:
                        break
                    tail.insert(0, e)
            buffer, carried = tail, len(tail)

        for element in page.elements:
            if element.course:
                flush(False)
                course = element.course
            elif element.kind == "heading" and _is_major(element.text, bool(course)):
                flush(False)
                major, course = element.text, ""
            elif buffer and len(_join(buffer)) + len(element.text) + 1 > size:
                flush(True)
            buffer.append(element)
        flush(False)

    unique: dict[str, Chunk] = {}
    for chunk in chunks:
        key = _fingerprint(chunk.text)
        if key in unique:
            if chunk.page not in (unique[key].page, *unique[key].also_on_pages):
                unique[key].also_on_pages.append(chunk.page)
        else:
            unique[key] = chunk
    return list(unique.values())
