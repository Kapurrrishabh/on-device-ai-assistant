"""The local index: passages in JSON, vectors in one NumPy file. Small enough to need no database."""

from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..config import Settings
from ..ingestion.chunk import Chunk

FORMAT = 3          # raise when extraction or chunking changes, so old indexes are rebuilt


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def index_key(document_sha: str, settings: Settings) -> str:
    recipe = f"{FORMAT}|{document_sha}|{settings.chunk_size}|{settings.chunk_overlap}|{settings.embed_model}"
    return hashlib.sha256(recipe.encode()).hexdigest()[:16]


def words(text: str) -> list[str]:
    """Tokens for keyword search. Course codes survive intact and simple plurals are folded."""
    out = []
    for token in re.findall(r"[a-z0-9]+(?:[.+#][a-z0-9+#]+)*", text.lower()):
        out.append(token[:-1] if len(token) > 3 and token.endswith("s") and not token.endswith("ss") else token)
    return out


class BM25:
    """Classic keyword ranking (k1=1.5, b=0.75) over a few hundred passages."""

    def __init__(self, texts: list[str], k1: float = 1.5, b: float = 0.75):
        self.docs = [Counter(words(t)) for t in texts]
        self.length = np.array([sum(d.values()) for d in self.docs], dtype=float)
        self.k1, self.b, self.mean = k1, b, float(self.length.mean()) if texts else 1.0
        frequency = Counter(t for d in self.docs for t in d)
        n = len(texts)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in frequency.items()}

    def scores(self, query: str) -> np.ndarray:
        total = np.zeros(len(self.docs))
        for term in set(words(query)):
            idf = self.idf.get(term)
            if idf is None:
                continue
            tf = np.array([d.get(term, 0) for d in self.docs], dtype=float)
            total += idf * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * self.length / self.mean))
        return total


@dataclass
class Index:
    chunks: list[Chunk]
    vectors: np.ndarray            # unit length, one row per chunk
    manifest: dict

    def __post_init__(self) -> None:
        self.bm25 = BM25([f"{c.section}\n{c.text}" for c in self.chunks])
        self.by_id = {c.id: c for c in self.chunks}

    def save(self, folder: Path) -> None:
        """Write to a temporary folder first, so an interrupted run never leaves half an index."""
        temporary = folder.with_name(folder.name + ".partial")
        shutil.rmtree(temporary, ignore_errors=True)
        temporary.mkdir(parents=True)
        np.save(temporary / "vectors.npy", self.vectors)
        (temporary / "chunks.json").write_text(
            json.dumps([c.to_dict() for c in self.chunks], ensure_ascii=False), encoding="utf-8")
        (temporary / "manifest.json").write_text(
            json.dumps(self.manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        shutil.rmtree(folder, ignore_errors=True)
        temporary.replace(folder)

    @classmethod
    def load(cls, folder: Path) -> "Index | None":
        """Return the saved index, or None if it is missing or damaged (the caller then rebuilds it)."""
        try:
            manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
            chunks = [Chunk(**c) for c in json.loads((folder / "chunks.json").read_text(encoding="utf-8"))]
            vectors = np.load(folder / "vectors.npy", allow_pickle=False)
        except (OSError, ValueError, TypeError, KeyError):
            return None
        if not chunks or vectors.ndim != 2 or len(chunks) != len(vectors) or not np.isfinite(vectors).all():
            return None
        return cls(chunks, vectors, manifest)
