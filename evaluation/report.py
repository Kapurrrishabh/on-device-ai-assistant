"""Combine the raw results with the review by hand, and write every table from that one source.

    python -m evaluation.report

Reads   baseline_results.json, optimised_results.json, manual_review.json, timing.json (if there)
Writes  baseline_results.csv, optimised_results.csv, summary.json, comparison_table.md, evaluation_workbook.xlsx
"""

from __future__ import annotations

import json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from . import metrics
from .run import write_csv

HERE = Path(__file__).parent
RUNS = {"baseline_results": "Before", "optimised_results": "After"}


def load(name: str) -> dict:
    record = json.loads((HERE / f"{name}.json").read_text(encoding="utf-8"))
    review = json.loads((HERE / "manual_review.json").read_text(encoding="utf-8")).get(name, {})
    for row in record["rows"]:
        judged = review.get(row["id"], {})
        row["score"] = judged.get("score", row["auto_score"])
        row["hallucination"] = judged.get("hallucination", "")
        row["review_note"] = judged.get("note", "")
    record["summary"] = metrics.summarise(record["rows"])
    return record


def percent(part: dict) -> str:
    return "not measured" if part["value"] is None else f"{part['value']:.0%} ({part['hits']} of {part['of']})"


def table(before: dict, after: dict, timing: dict | None) -> list[tuple[str, str, str]]:
    a, b = before["summary"], after["summary"]
    rows = [(label, percent(a[key]), percent(b[key])) for label, key in (
        ("Answers fully correct", "accuracy"), ("  easy questions", "accuracy_easy"), ("  hard questions", "accuracy_hard"))]
    rows += [("Mean score (part answers count half)", f"{a['mean_score']:.2f}", f"{b['mean_score']:.2f}")]
    rows += [(label, percent(a[key]), percent(b[key])) for label, key in (
        ("Correctly said 'not in the document'", "abstention"), ("Made up an answer to a question without one", "hallucination"),
        ("  the same in the model's raw draft", "hallucination_before_checks"), ("Answers with a wrong or unsupported statement", "unsupported_claims"),
        ("  of these, shown as 'Supported' without a warning", "unflagged_claims"),
        ("Wrongly refused", "wrong_refusals"), ("Citations that really stand on the page", "citation_validity"),
        ("Citations on an expected page", "citation_accuracy"), ("Answers with at least one such citation", "citation_coverage"),
        ("An expected page was found by the search", "retrieval_hit"))]
    rows += [("Share of all expected pages found", f"{a['page_recall']:.0%}", f"{b['page_recall']:.0%}")]
    t = {k: (timing or {}).get(k, v["summary"]) for k, v in (("baseline_results", before), ("optimised_results", after))}
    for label, key, unit in (("Time for an answer, average", "seconds_mean", "s"), ("Time for an answer, middle value", "seconds_median", "s"),
                             ("Slowest answer", "seconds_max", "s"), ("Highest memory use, everything together", "peak_memory_mb", "GB")):
        x, y = (t[n][key] for n in RUNS)
        rows.append((label, *(f"{v / 1024:.1f} GB" if unit == "GB" else f"{v:.1f} s" for v in (x, y))))
    return rows


def workbook(before: dict, after: dict, rows: list, changed: str, follow=None) -> None:
    book = Workbook()
    ink, light = PatternFill("solid", fgColor="0B1F3A"), PatternFill("solid", fgColor="F4F6FA")
    tone = {1.0: PatternFill("solid", fgColor="DDF0E3"), 0.5: PatternFill("solid", fgColor="FFF3CF"), 0.0: PatternFill("solid", fgColor="F9DCDC")}
    thin = Side(style="thin", color="C9D1DE")
    font, bold = Font(name="Arial", size=10), Font(name="Arial", size=10, bold=True)

    def fill(sheet, start: int, header: list[str], body: list[list], widths: list[int], score_at: tuple[int, ...] = ()) -> None:
        for c, h in enumerate(header, 1):
            cell = sheet.cell(start, c, h)
            cell.font, cell.fill = Font(name="Arial", size=10, bold=True, color="FFFFFF"), ink
            cell.alignment = Alignment(wrap_text=True, vertical="center")
            sheet.column_dimensions[get_column_letter(c)].width = widths[c - 1]
        for r, line in enumerate(body, start + 1):
            for c, v in enumerate(line, 1):
                cell = sheet.cell(r, c, v)
                cell.font, cell.border = font, Border(thin, thin, thin, thin)
                cell.alignment = Alignment(wrap_text=True, vertical="top")
                if c in score_at and v in tone:
                    cell.fill, cell.font = tone[v], bold
        sheet.sheet_view.showGridLines = False

    first = book.active
    first.title = "Before and after"
    first["A1"], first["A1"].font = "Pramaan: 25 questions, one change", Font(name="Arial", size=15, bold=True)
    first["A2"], first["A2"].font = changed, font
    fill(first, 4, ["Measure", "Before", "After"], [list(r) for r in rows], [48, 26, 26])
    for cell in first["A"][4:]:
        cell.fill = light

    one = book.create_sheet("All 25 questions")
    pairs = zip(before["rows"], after["rows"])
    label = {"easy": "easy", "hard": "hard", "absent": "not in the document"}
    pages = lambda r: ", ".join(map(str, dict.fromkeys(c["page"] for c in r["citations"]))) or "none"
    fill(one, 1, ["No.", "Kind", "Question", "Expected answer", "Expected pages (PDF)", "Answer before", "Pages cited", "Score before", "Remark",
                  "Answer after", "Pages cited", "Score after", "Remark"],
         [[a["id"], label[a["difficulty"]], a["question"], a["expected"], ", ".join(map(str, a["expected_pages"])) or "none",
           f"[{a['status']}] {a['answer']}", pages(a), a["score"], a["review_note"],
           f"[{b['status']}] {b['answer']}", pages(b), b["score"], b["review_note"]] for a, b in pairs],
         [6, 13, 38, 42, 12, 55, 10, 8, 34, 55, 10, 8, 34], (8, 12))
    one.freeze_panes = "D2"

    for name, record in (("Raw data before", before), ("Raw data after", after)):
        sheet = book.create_sheet(name)
        keys = ["id", "status", "draft", "retrieved_pages", "page_recall", "auto_score", "score", "hallucination", "drafted_claim", "seconds",
                "retrieval_s", "first_word_s", "peak_total_mb", "peak_app_mb", "peak_ollama_mb", "best_similarity", "prompt_tokens", "answer_tokens"]
        fill(sheet, 1, ["Question", "Status", "Raw draft of the model", "Pages found", "Share of expected pages", "Score by rule", "Score after review",
                        "Unsupported statement", "Draft makes a claim", "Seconds", "of that search", "First word after", "Peak memory MB", "of that app",
                        "of that model server", "Best similarity", "Tokens in", "Tokens out"],
             [[", ".join(map(str, r[k])) if isinstance(r[k], list) else r[k] for k in keys] for r in record["rows"]],
             [9, 18, 70, 18, 10, 8, 8, 30, 9, 9, 9, 9, 10, 9, 10, 10, 9, 9], (6, 7))
        sheet.freeze_panes = "B2"

    if follow:
        sheet = book.create_sheet("Follow-up, larger model")
        fill(sheet, 1, ["No.", "Kind", "Question", "Expected answer", "Answer of Granite 4.0 Micro", "Pages cited", "Score", "Remark"],
             [[r["id"], label[r["difficulty"]], r["question"], r["expected"], f"[{r['status']}] {r['answer']}", pages(r), r["score"], r["review_note"]]
              for r in follow[0]["rows"]], [6, 13, 38, 42, 60, 10, 8, 40], (7,))
        sheet.freeze_panes = "D2"

    meaning = book.create_sheet("What the numbers mean")
    lines = [l for l in metrics.__doc__.splitlines()[4:] if l.strip()]
    for r, line in enumerate(lines, 1):
        meaning.cell(r, 1, line).font = Font(name="Menlo", size=10)
    meaning.column_dimensions["A"].width = 130
    settings = [["Setting", "Before", "After"], *[[k, str(before["settings"][k]), str(after["settings"][k])] for k in before["settings"]],
                ["app code", before["fingerprint"]["app_code"], after["fingerprint"]["app_code"]],
                ["questions", before["fingerprint"]["questions"], after["fingerprint"]["questions"]],
                ["Ollama", before["ollama"], after["ollama"]]]
    sheet = book.create_sheet("Settings of both runs")
    fill(sheet, 1, settings[0], settings[1:], [26, 34, 34])
    book.save(HERE / "evaluation_workbook.xlsx")


def follow_up(before: dict, rows: list) -> tuple[dict, list[str]] | None:
    """The one declared follow-up: the baseline again with a larger model."""
    path = HERE / "runs" / "followup_granite.json"
    if not path.exists():
        return None
    record = json.loads(path.read_text(encoding="utf-8"))
    review = json.loads((HERE / "manual_review.json").read_text(encoding="utf-8")).get("followup_granite", {})
    for row in record["rows"]:
        judged = review.get(row["id"], {})
        row |= {"score": judged.get("score", row["auto_score"]), "hallucination": judged.get("hallucination", ""), "review_note": judged.get("note", "")}
    record["summary"] = metrics.summarise(record["rows"])
    write_csv(path.with_suffix(".csv"), record["rows"])
    both = table(before, record, None)
    text = ["| Measure | Qwen3.5 2B (baseline) | Granite 4.0 Micro (follow-up) |", "|---|---:|---:|",
            *[f"| {'&nbsp;&nbsp;' if a.startswith('  ') else ''}{a.strip()} | {b} | {c} |" for a, b, c in both]]
    (HERE / "followup_table.md").write_text("\n".join(text) + "\n", encoding="utf-8")
    return record, text


def main() -> None:
    before, after = (load(n) for n in RUNS)
    same = {k: (before["settings"][k], after["settings"][k]) for k in before["settings"] if before["settings"][k] != after["settings"][k]}
    if len(same) != 1 or before["fingerprint"] != after["fingerprint"]:
        raise SystemExit(f"This is not a one-variable experiment: {same}, {before['fingerprint']}, {after['fingerprint']}")
    [(name, (old, new))] = same.items()
    changed = f"One setting was changed: {name} from {old} to {new}. Code, questions, model and everything else are the same."
    path = HERE / "timing.json"
    timing = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    rows = table(before, after, timing)
    for n, record in zip(RUNS, (before, after)):
        write_csv(HERE / f"{n}.csv", record["rows"])
    text = [f"| Measure | Before ({name} = {old}) | After ({name} = {new}) |", "|---|---:|---:|",
            *[f"| {'&nbsp;&nbsp;' if a.startswith('  ') else ''}{a.strip()} | {b} | {c} |" for a, b, c in rows]]
    (HERE / "comparison_table.md").write_text("\n".join(text) + "\n", encoding="utf-8")
    follow = follow_up(before, rows)
    note = json.loads((HERE / "manual_review.json").read_text(encoding="utf-8")).get("_note", "")
    (HERE / "summary.json").write_text(json.dumps({
        "intro": "25 questions written for this document: 10 easy, 10 hard, 5 whose answer is not in it. " + changed,
        "before_name": "Before", "after_name": "After", "rows": [[a.strip(), b, c] for a, b, c in rows], "note": note,
        "before": before["summary"], "after": after["summary"], "timing": timing}, indent=1, ensure_ascii=False), encoding="utf-8")
    workbook(before, after, rows, changed, follow)
    print("\n".join(text))
    if follow:
        print("\n".join(follow[1]))


if __name__ == "__main__":
    main()
