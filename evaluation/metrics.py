"""How each number in the report is calculated. Everything here is plain arithmetic over saved results.

Definitions
-----------
answer accuracy      answerable questions scored fully correct / 20
                     (score 1 = every required fact, nothing wrong; 0.5 = part of it; 0 = wrong or refused)
retrieval hit rate   answerable questions where at least one expected page was among the retrieved passages / 20
page recall          expected pages that were retrieved / all expected pages, averaged over the 20 questions
citation validity    shown citations whose quoted passage really stands on the cited PDF page / shown citations
                     (checked against the original PDF, not against our own index)
citation accuracy    shown citations that point to an expected page / shown citations for answerable questions
citation coverage    answered questions with at least one citation on an expected page / answered questions
correct abstention   unanswerable questions the user is told are not in the document / 5
hallucination rate   unanswerable questions that got a factual answer / 5
  before the checks  the same, for the model's raw draft, before our code looked at it
wrong refusals       answerable questions that were refused / 20
unsupported claims   answers to answerable questions that contain a statement the document does not support,
                     found by reading every answer against the PDF (manual_review.json)
  not flagged        the same, but the assistant still showed the answer as "Supported". The dangerous kind
"""

from __future__ import annotations

import re
import statistics

from app.generation.verify import SAYS_NOTHING

REFUSED = {"Not found", "Needs clarification"}


def auto_score(item: dict, answer: str, status: str) -> tuple[float, list[int]]:
    """Score from the required facts. Returns the score and the numbers of the missing facts."""
    if item["difficulty"] == "absent":
        return (1.0 if status in REFUSED else 0.0), []
    if status in REFUSED:
        return 0.0, list(range(1, len(item["facts"]) + 1))
    missing = [i for i, options in enumerate(item["facts"], 1)
               if not any(re.search(o, answer, re.I | re.S) if o != r"\bC\b(?!\+|#)" else re.search(o, answer)
                          for o in options)]
    wrong = any(re.search(w, answer, re.I) for w in item["wrong"])
    if not missing and not wrong:
        return 1.0, []
    return (0.5 if len(missing) < len(item["facts"]) else 0.0), missing


def drafted_a_claim(draft: str) -> bool:
    """Did the model itself state something, before our code checked it?"""
    text = draft.strip()
    if not text:
        return False
    text = re.sub(r"^\W*interpretation:\s*", "", text, flags=re.I)
    head = re.sub(r"[\W_]+", "", text[:24]).upper()
    if head.startswith("NOTFOUND") or head.startswith("CLARIFY"):
        return False
    # "The passages do not state ..." is a refusal in other words. The question itself may be repeated first.
    first = [s for s in re.split(r"(?<=[.!?])\s+", text) if not re.match(r"the question (is|asks)", s, re.I)][:1]
    return not (first and SAYS_NOTHING.search(first[0])) and not SAYS_NOTHING.search(text.split("\n")[0])


def share(hits: int, of: int) -> dict:
    return {"value": round(hits / of, 4) if of else None, "hits": hits, "of": of}


def summarise(rows: list[dict]) -> dict:
    answerable = [r for r in rows if r["difficulty"] != "absent"]
    absent = [r for r in rows if r["difficulty"] == "absent"]
    answered = [r for r in answerable if r["status"] not in REFUSED]
    cites = [c for r in rows for c in r["citations"]]
    good_cites = [c for r in answerable for c in r["citations"]]
    times = [r["seconds"] for r in rows]

    def by(kind: str) -> dict:
        mine = [r for r in answerable if r["difficulty"] == kind]
        return share(sum(r["score"] == 1 for r in mine), len(mine))

    return {
        "questions": len(rows),
        "accuracy": share(sum(r["score"] == 1 for r in answerable), len(answerable)),
        "accuracy_easy": by("easy"), "accuracy_hard": by("hard"),
        "mean_score": round(statistics.mean(r["score"] for r in answerable), 4) if answerable else None,
        "retrieval_hit": share(sum(r["page_hit"] for r in answerable), len(answerable)),
        "page_recall": round(statistics.mean(r["page_recall"] for r in answerable), 4) if answerable else None,
        "citation_validity": share(sum(c["valid"] for c in cites), len(cites)),
        "citation_accuracy": share(sum(c["expected_page"] for c in good_cites), len(good_cites)),
        "citation_coverage": share(sum(any(c["expected_page"] for c in r["citations"]) for r in answered), len(answered)),
        "abstention": share(sum(r["status"] in REFUSED for r in absent), len(absent)),
        "hallucination": share(sum(r["status"] not in REFUSED for r in absent), len(absent)),
        "hallucination_before_checks": share(sum(r["drafted_claim"] for r in absent), len(absent)),
        "wrong_refusals": share(sum(r["status"] in REFUSED for r in answerable), len(answerable)),
        "unsupported_claims": share(sum(bool(r["hallucination"]) for r in answered), len(answered)),
        "unflagged_claims": share(sum(bool(r["hallucination"]) and r["status"] == "Supported" for r in answered), len(answered)),
        "seconds_mean": round(statistics.mean(times), 2), "seconds_median": round(statistics.median(times), 2),
        "seconds_max": round(max(times), 2),
        "peak_memory_mb": max(r["peak_total_mb"] for r in rows),
        "peak_app_mb": max(r["peak_app_mb"] for r in rows), "peak_ollama_mb": max(r["peak_ollama_mb"] for r in rows),
    }
