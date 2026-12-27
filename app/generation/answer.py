"""The full path from a question to a checked answer with its evidence."""

from __future__ import annotations

import re
import time
from typing import Iterator

from ..config import Settings
from ..errors import AssistantError
from ..monitor import MemoryWatch, snapshot
from ..ollama import Ollama
from ..retrieval.index import Index
from ..retrieval.search import Hit, search
from .prompt import PROMPTS, build_user_message
from .verify import CITATION, Review, review, supporting_lines

NOT_FOUND_TEXT = "I could not find this in the document."
SUPPORTED, PARTIAL, NOT_FOUND, CLARIFY = "Supported", "Partially supported", "Not found", "Needs clarification"


def _source(number: int, hit: Hit, statements: list[str]) -> dict:
    chunk = hit.chunk
    lines = supporting_lines(hit, statements) if statements else []
    return {
        "n": number, "chunk_id": chunk.id, "document": chunk.document,
        "page": chunk.page, "printed_page": chunk.printed_page, "also_on_pages": chunk.also_on_pages,
        "section": chunk.section, "passage": chunk.text,
        "quote": " … ".join(chunk.lines[i][0] for i in lines), "highlight": lines,
        "top": round(chunk.lines[lines[0] if lines else 0][2] / chunk.page_height, 3),
        "similarity": round(hit.similarity, 3), "keyword_score": round(hit.keyword_score, 2), "rank": hit.rank,
    }


def finalise(draft: str, hits: list[Hit], question: str) -> dict:
    """Turn the model's draft into what the user may see."""
    text = draft.strip()
    everything = dict(enumerate(hits, 1))
    result = {"draft": text, "invalid_citations": [], "unsupported": [], "notes": [], "sources": []}

    if match := re.match(r"\W*CLARIFY:?\s*(.+)", text, re.S | re.I):
        return {**result, "status": CLARIFY, "answer": CITATION.sub("", match[1]).strip()}
    head = re.sub(r"[\W_]+", "", text[:24]).upper()
    if not text or head.startswith("NOTFOUND"):
        return {**result, "status": NOT_FOUND, "answer": NOT_FOUND_TEXT}

    text = re.sub(r"\s*\bNOT_FOUND\b\.?", "", text).strip()
    checked: Review = review(text, hits, question)
    result["invalid_citations"] = checked.invalid_citations
    result["unsupported"] = [s.text for s in checked.sentences if not s.supported and not s.says_nothing]
    if checked.refuses:
        return {**result, "unsupported": [], "status": NOT_FOUND, "answer": NOT_FOUND_TEXT}
    if checked.only_interprets:                         # a guess, even if it sounds good
        result["notes"].append("The model could only offer an interpretation without direct evidence, so it is not shown.")
        return {**result, "status": NOT_FOUND, "answer": NOT_FOUND_TEXT}
    if checked.supported == 0:
        result["notes"].append("The model drafted an answer, but it could not be matched to the document, so it is not shown.")
        return {**result, "status": NOT_FOUND, "answer": NOT_FOUND_TEXT}

    text = checked.text()
    if any(s.added_by_checker for s in checked.sentences):
        result["notes"].append("At least one citation was added or moved by the checker, because the model left it out or pointed to the wrong place.")
    absent = sorted({n for s in checked.sentences for n in s.missing})
    if absent:
        result["notes"].append(f"Not written in the cited passage: {', '.join(absent)}. Treat it as a calculation or an error.")
    if result["unsupported"]:
        result["notes"].append(f"{len(result['unsupported'])} statement(s) could not be matched to the cited passage.")
    if any(s.interpretation for s in checked.sentences):
        result["notes"].append("Contains an interpretation, not only direct statements.")

    gap = any(s.says_nothing for s in checked.sentences) or re.search(r"^not stated:", text, re.I | re.M)
    complete = not result["unsupported"] and not gap and not any(s.interpretation for s in checked.sentences)
    result["sources"] = [
        _source(n, everything[n], [s.text for s in checked.sentences if n in s.cited]) for n in checked.cited]
    return {**result, "status": SUPPORTED if complete else PARTIAL, "answer": text}


def answer(question: str, index: Index, ollama: Ollama, settings: Settings) -> Iterator[dict]:
    """Yields progress events; the last one has type "final". May tidy up memory after that."""
    started = time.perf_counter()
    question = re.sub(r"\s+", " ", question).strip()[:1000]
    with MemoryWatch() as memory:
        vector = ollama.embed([question], "query")[0]
        hits = search(index, question, vector, settings.top_k, settings.retrieval)
        retrieval_s = time.perf_counter() - started
        best = max((h.similarity for h in hits), default=0.0)
        yield {"type": "retrieval", "seconds": round(retrieval_s, 3), "best_similarity": round(best, 3),
               "pages": [h.chunk.page for h in hits]}

        draft, stats, first_word = "", {}, None
        gated = best < settings.min_similarity
        if not gated:
            thinking = False
            for piece in ollama.chat(PROMPTS[settings.prompt], build_user_message(question, hits)):
                if "thinking" in piece:
                    if not thinking:
                        thinking = True
                        yield {"type": "thinking"}
                elif "text" in piece:
                    first_word = first_word or time.perf_counter() - started
                    draft += piece["text"]
                    yield {"type": "text", "text": piece["text"]}
                else:
                    stats = piece["stats"]
        result = finalise(draft, hits, question)
        if gated:
            result["notes"] = ["Nothing in the document is close enough to this question, so the model was not asked."]
        elif stats.get("stopped_by") == "length":
            result["notes"].append("The answer reached the length limit and may be cut short.")

    yield {"type": "final", "question": question, **result,
           "retrieved": [_source(n, h, []) for n, h in enumerate(hits, 1)],
           "retrieval": {"mode": settings.retrieval, "top_k": settings.top_k, "best_similarity": round(best, 3),
                         "threshold": settings.min_similarity, "gated": gated},
           "timing": {"total_s": round(time.perf_counter() - started, 3), "retrieval_s": round(retrieval_s, 3),
                      "first_word_s": round(first_word, 3) if first_word else None, **stats},
           "memory": memory.report()}

    if snapshot()["ollama_mb"] > settings.model_memory_limit_mb:
        try:
            ollama.reload(settings.llm_model)
        except AssistantError:
            pass                                        # the next question reports it, if it is still a problem
