"""Find the passages most likely to contain the answer."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..ingestion.chunk import Chunk
from .index import Index

RRF_K = 60          # standard constant for reciprocal rank fusion
POOL = 30           # candidates taken from each ranking before fusion


@dataclass
class Hit:
    chunk: Chunk
    similarity: float              # cosine, -1..1
    keyword_score: float
    rank: int


def search(index: Index, question: str, query_vector: list[float], top_k: int, mode: str) -> list[Hit]:
    query = np.asarray(query_vector, dtype=np.float32)
    query = query / (np.linalg.norm(query) or 1.0)
    cosine = index.vectors @ query
    keyword = index.bm25.scores(question)

    if mode == "hybrid":
        fused = np.zeros(len(cosine))
        for scores in (cosine, keyword):
            order = np.argsort(-scores, kind="stable")[:POOL]
            for position, i in enumerate(order):
                if scores[i] > 0:
                    fused[i] += 1.0 / (RRF_K + position + 1)
        order = np.argsort(-fused, kind="stable")
    else:
        order = np.argsort(-cosine, kind="stable")

    return [Hit(index.chunks[i], float(cosine[i]), float(keyword[i]), r + 1) for r, i in enumerate(order[:top_k])]
