"""PDF in, searchable index out. Reuses a saved index when document and settings are unchanged."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import numpy as np

from ..config import Settings
from ..errors import DocumentError
from ..ollama import Ollama
from ..retrieval.index import Index, file_sha256, index_key
from .chunk import chunk_pages
from .extract import extract_pages, open_document

BATCH = 16
Report = Callable[[str, int, int], None]


def build_or_load(settings: Settings, ollama: Ollama, report: Report = lambda *_: None,
                  path: Path | None = None, rebuild: bool = False) -> tuple[Index, bool]:
    """Return (index, was_reused)."""
    path = path or settings.document_path
    open_document(path).close()                       # clear message for missing, damaged or locked files
    sha = file_sha256(path)
    folder = settings.index_path / index_key(sha, settings)
    if not rebuild and (saved := Index.load(folder)):
        return saved, True

    started = time.perf_counter()
    report("Reading pages", 0, 1)
    pages = extract_pages(path, progress=lambda a, b: report("Reading pages", a, b))
    chunks = chunk_pages(pages, path.name, settings.chunk_size, settings.chunk_overlap)
    if not chunks:
        raise DocumentError(f"{path.name} has text, but no passage was long enough to search.")

    vectors: list[list[float]] = []
    for i in range(0, len(chunks), BATCH):
        batch = chunks[i:i + BATCH]
        report("Building the search index", i, len(chunks))
        vectors += ollama.embed([c.text for c in batch], "document", [c.section for c in batch])
    matrix = np.asarray(vectors, dtype=np.float32)
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)

    index = Index(chunks, matrix, {
        "document": path.name, "sha256": sha, "pages": len(pages),
        "pages_with_passages": len({c.page for c in chunks}), "chunks": len(chunks),
        "chunk_size": settings.chunk_size, "chunk_overlap": settings.chunk_overlap,
        "embed_model": settings.embed_model, "vector_size": int(matrix.shape[1]),
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "build_seconds": round(time.perf_counter() - started, 1)})
    index.save(folder)
    report("Ready", len(chunks), len(chunks))
    return index, False
