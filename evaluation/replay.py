"""Run saved drafts of the model through the current checker, without asking the model again.

    python -m evaluation.replay evaluation/baseline_results.json [...]

Allowed because the drafts do not depend on the checker, and because the model gives the same draft each
time (temperature 0, fixed seed; 25 of 25 were identical in two separate runs). Times and memory stay those
of the original run. The original file is kept in runs/first_checker/.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pymupdf

from app.config import load_settings
from app.generation.answer import _source, finalise
from app.ingestion.pipeline import build_or_load
from app.ollama import Ollama
from app.retrieval.search import search

from .metrics import summarise
from .run import HERE, fingerprint, row_for, write_csv


def replay(path: Path) -> None:
    record = json.loads(path.read_text(encoding="utf-8"))
    settings = load_settings(**record["settings"])
    ollama = Ollama(settings)
    index, _ = build_or_load(settings, ollama)
    items = {q["id"]: q for q in json.loads((HERE / "questions.json").read_text(encoding="utf-8"))}
    rows, changed = [], []
    with pymupdf.open(settings.document_path) as document:
        for old in record["rows"]:
            hits = search(index, old["question"], ollama.embed([old["question"]], "query")[0], settings.top_k, settings.retrieval)
            assert [h.chunk.page for h in hits] == old["retrieved_pages"], old["id"]
            result = finalise(old["draft"], hits, old["question"])
            result |= {"retrieved": [_source(n, h, []) for n, h in enumerate(hits, 1)],
                       "retrieval": {"gated": old["gated"], "best_similarity": old["best_similarity"]},
                       "timing": {"total_s": old["seconds"], "retrieval_s": old["retrieval_s"], "first_word_s": old["first_word_s"],
                                  "prompt_tokens": old["prompt_tokens"], "answer_tokens": old["answer_tokens"]},
                       "memory": {k: old[k] for k in ("peak_total_mb", "peak_app_mb", "peak_ollama_mb")}}
            row = row_for(items[old["id"]], result, document)
            if (row["status"], row["answer"]) != (old["status"], old["answer"]):
                changed.append((old["id"], old["status"], old["auto_score"], row["status"], row["auto_score"]))
            rows.append(row)
    record.update(rows=rows, summary=summarise(rows), fingerprint=fingerprint(), replayed=True)
    path.write_text(json.dumps(record, indent=1, ensure_ascii=False), encoding="utf-8")
    write_csv(path.with_suffix(".csv"), rows)
    print(path.name, "changed:", changed)


if __name__ == "__main__":
    for name in sys.argv[1:]:
        replay(Path(name))
