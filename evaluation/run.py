"""Ask every question once, with fixed settings, and save everything that happened.

    python -m evaluation.run --name baseline_results
    python -m evaluation.run --name optimised_results --prompt v2
    python -m evaluation.run --set dev --name dev_granite --model granite4:micro

Settings are read once before the first question and written into the result file.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import re
from datetime import datetime, timezone
from pathlib import Path

import psutil
import pymupdf

from app import monitor
from app.config import load_settings
from app.generation.answer import answer
from app.ingestion.pipeline import build_or_load
from app.ollama import Ollama

from .metrics import auto_score, drafted_a_claim, summarise

HERE = Path(__file__).parent
WARM_UP = "What is this document about?"


def on_page(document, page: int, passage: str) -> bool:
    """Independent check against the original PDF: do the words of the passage stand on that page?

    Column names are repeated by us for every table row ("Credits: 3"), so they are left out here.
    """
    there = set(re.findall(r"\w+", document[page - 1].get_text().lower()))
    wanted = re.findall(r"\w+", re.sub(r"(^|\| )[^|:\n]{1,40}: ", " ", passage, flags=re.M).lower())
    return bool(wanted) and sum(w in there for w in wanted) / len(wanted) >= 0.95


def row_for(item: dict, result: dict, document, retrieval_only: bool = False) -> dict:
    pages = [h["page"] for h in result["retrieved"]]
    wanted = set(item["pages"])
    reached = {p for h in result["retrieved"] for p in (h["page"], *h["also_on_pages"])}
    score, missing = auto_score(item, result["answer"], result["status"])
    citations = [{"page": s["page"], "chunk": s["chunk_id"], "valid": on_page(document, s["page"], s["passage"]),
                  "expected_page": s["page"] in wanted, "quote": s["quote"]} for s in result["sources"]]
    return {
        "id": item["id"], "difficulty": item["difficulty"], "question": item["question"], "expected": item["expected"],
        "expected_pages": item["pages"], "criteria": item["criteria"], "status": result["status"],
        "answer": result["answer"], "draft": result["draft"], "drafted_claim": drafted_a_claim(result["draft"]),
        "retrieved_pages": pages, "page_hit": bool(wanted & reached),
        "page_recall": round(len(wanted & reached) / len(wanted), 3) if wanted else None,
        "citations": citations, "auto_score": score, "score": score, "missing_facts": missing,
        "hallucination": "", "review_note": "", "notes": result["notes"], "gated": result["retrieval"]["gated"],
        "best_similarity": result["retrieval"]["best_similarity"], "seconds": result["timing"]["total_s"],
        "retrieval_s": result["timing"]["retrieval_s"], "first_word_s": result["timing"]["first_word_s"],
        "prompt_tokens": result["timing"].get("prompt_tokens"), "answer_tokens": result["timing"].get("answer_tokens"),
        **{k: result["memory"][k] for k in ("peak_total_mb", "peak_app_mb", "peak_ollama_mb")},
    }


def fingerprint() -> dict:
    """Proves that both runs used the same code and the same questions."""
    code = hashlib.sha256()
    for path in sorted((HERE.parent / "app").rglob("*.py")):
        code.update(path.read_bytes())
    return {"app_code": code.hexdigest()[:16], "questions": hashlib.sha256((HERE / "questions.json").read_bytes()).hexdigest()[:16]}


def on_battery() -> bool | None:
    battery = psutil.sensors_battery()
    return None if battery is None else not battery.power_plugged


COLUMNS = ["id", "difficulty", "question", "expected", "expected_pages", "criteria", "status", "answer",
           "retrieved_pages", "cited_pages", "citations_valid", "page_hit", "page_recall", "auto_score", "score",
           "hallucination", "review_note", "drafted_claim", "draft", "seconds", "retrieval_s", "first_word_s",
           "peak_total_mb", "peak_app_mb", "peak_ollama_mb", "best_similarity", "gated", "prompt_tokens", "answer_tokens"]


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            join = lambda v: " ".join(map(str, v))
            writer.writerow({**r, "expected_pages": join(r["expected_pages"]), "retrieved_pages": join(r["retrieved_pages"]),
                             "cited_pages": join(c["page"] for c in r["citations"]),
                             "citations_valid": f"{sum(c['valid'] for c in r['citations'])}/{len(r['citations'])}"})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", required=True, help="name of the result files, without ending")
    parser.add_argument("--set", choices=["test", "dev", "dev_hard"], default="test")
    parser.add_argument("--out", type=Path, default=HERE)
    for option in ("model", "embed-model", "retrieval", "prompt", "think"):
        parser.add_argument(f"--{option}")
    for option in ("top-k", "chunk-size", "chunk-overlap", "num-ctx"):
        parser.add_argument(f"--{option}", type=int)
    parser.add_argument("--min-similarity", type=float)
    a = parser.parse_args()
    changed = {k: v for k, v in {
        "llm_model": a.model, "embed_model": a.embed_model, "retrieval": a.retrieval, "prompt": a.prompt, "think": a.think, "top_k": a.top_k,
        "chunk_size": a.chunk_size, "chunk_overlap": a.chunk_overlap, "num_ctx": a.num_ctx,
        "min_similarity": a.min_similarity}.items() if v is not None}
    settings = load_settings(**changed)
    ollama = Ollama(settings)
    facts = ollama.check_language_model(settings.llm_model)
    index, _ = build_or_load(settings, ollama)
    items = json.loads((HERE / ({"test": "questions.json", "dev": "dev_questions.json", "dev_hard": "dev_hard_questions.json"}[a.set])).read_text(encoding="utf-8"))

    before = monitor.system()
    for _ in answer(WARM_UP, index, ollama, settings):          # loads both models; not counted
        pass
    rows = []
    with pymupdf.open(settings.document_path) as document:
        for item in items:
            *_, result = answer(item["question"], index, ollama, settings)
            rows.append(row_for(item, result, document))
            r = rows[-1]
            print(f"{r['id']} {r['score']:.1f} {r['status']:<20} {r['seconds']:6.1f}s  pages {r['retrieved_pages']}  "
                  f"{r['answer'][:110]!r}", flush=True)
    record = {
        "name": a.name, "set": a.set, "ran_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "settings": {k: getattr(settings, k) for k in ("llm_model", "embed_model", "chunk_size", "chunk_overlap", "retrieval", "prompt", "think",
                     "top_k", "min_similarity", "num_ctx", "max_answer_tokens", "temperature", "seed")},
        "fingerprint": fingerprint(), "model": facts, "ollama": ollama.version(), "index": index.manifest,
        "machine": {"system": platform.platform(), "chip": platform.machine(), "on_battery": on_battery(), "before": before, "after": monitor.system()},
        "loaded_models": [{"name": m["name"], "size_mb": round(m["size"] / 1e6)} for m in ollama.loaded()],
        "summary": summarise(rows), "rows": rows}
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / f"{a.name}.json").write_text(json.dumps(record, indent=1, ensure_ascii=False), encoding="utf-8")
    write_csv(a.out / f"{a.name}.csv", rows)
    print(json.dumps(record["summary"], indent=1))
    print(json.dumps(record["machine"]), record["loaded_models"])


if __name__ == "__main__":
    main()
