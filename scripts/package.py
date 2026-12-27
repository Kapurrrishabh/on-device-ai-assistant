"""Builds the folders next to the repository for Google Drive. Always copies, so nothing can drift apart.

    python scripts/package.py
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT = REPO.parent.parent
PRIVATE = OUT / "00_Only_For_You"          # personal notes, never part of the repository
CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
STYLE = """body{font:14px/1.5 -apple-system,Arial,sans-serif;color:#17202e;max-width:760px;margin:0 auto}
h1{font-size:25px;line-height:1.2;margin:0 0 14px}h2{font-size:17px;margin:24px 0 8px}h3{font-size:14px}
table{border-collapse:collapse;width:100%;font-size:12px;margin:10px 0}th,td{border:1px solid #c9d1de;padding:6px 8px;text-align:left;vertical-align:top}
th{background:#0b1f3a;color:#fff}td:has(+td)~td{}code{background:#f0f3f8;padding:1px 4px;border-radius:3px;font-size:12px}
pre{background:#f0f3f8;padding:10px;white-space:pre-wrap}img{max-width:100%}tr{break-inside:avoid}h2,h3{break-after:avoid}@page{margin:16mm}"""

FLOW = """**Once for each document:** PDF → read pages (text, tables, positions) → cut into passages, never across a page or a course → embeddings (EmbeddingGemma 300M) → index on disk

**For each question:** search the best passages → Qwen3.5 2B drafts an answer and cites passage numbers → the checker compares numbers, names and words → answer with pages → the real PDF page with the evidence marked

**Not found** is the result if nothing similar was found, if the model says so, or if the checker finds no support."""

FOLDERS = {
    "02_Evaluation_Results": ["evaluation/evaluation_workbook.xlsx", "evaluation/comparison_report.md", "evaluation/failure_analysis.md",
                              "evaluation/questions.csv", "evaluation/baseline_results.csv", "evaluation/optimised_results.csv", "reports/experiment_log.md"],
    "03_University_Research": ["university_research/university_scores.xlsx", "university_research/top_five_summary.md", "university_research/methodology.md",
                               "university_research/university_scores.csv", "university_research/sources.csv"],
    "04_Product_Pitch": ["pitch/pitch_script.md", "pitch/storyboard.md", "pitch/demo_instructions.md"],
    "05_Project_Documentation": ["README.md", "ARCHITECTURE.md", "docs/RESEARCH_AND_ARCHITECTURE.md", "docs/RESEARCH_SOURCES.md", "docs/ISSUES_AND_FIXES.md",
                                 "docs/PROJECT_STATE.md", "docs/PLAN_OF_ACTION.md", "docs/ACCEPTANCE_GATES.md", "data/document_metadata.json",
                                 "data/documents/AICTE_BTech_CSE_AI_DS_Model_Curriculum_2021.pdf"],
    "06_Submission_Notes": ["tools_and_time_spent.md", "reports/week_one_plan.md"],
}


def to_pdf(source: Path, target: Path) -> None:
    """Google Drive shows Markdown as raw text, so every text also comes as a PDF."""
    import markdown

    text = source.read_text(encoding="utf-8")
    text = re.sub(r"```mermaid.*?```", FLOW, text, flags=re.S)             # a PDF cannot draw it
    small = "body{font-size:11.5px;line-height:1.35}h1{font-size:20px}h2{font-size:14px;margin:12px 0 4px}table,code{font-size:10.5px}td,th{padding:3px 6px}p,ul{margin:6px 0}@page{margin:12mm}"
    style = STYLE + (small if source.stem == "tools_and_time_spent" else "")
    html = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists"])
    page = target.with_suffix(".tmp.html")
    page.write_text(f"<!doctype html><meta charset=utf-8><base href='{source.parent.as_uri()}/'><style>{style}</style>{html}", encoding="utf-8")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:               # one profile each, or they block each other
        subprocess.run([str(CHROME), "--headless", "--disable-gpu", f"--user-data-dir={profile}", "--no-first-run", "--no-pdf-header-footer",
                        f"--print-to-pdf={target}", page.as_uri()], check=True, capture_output=True, timeout=60)
    page.unlink()


def find(name: str) -> Path:
    return REPO / name if (REPO / name).exists() else PRIVATE / name


def main() -> None:
    missing = [f for files in FOLDERS.values() for f in files if not find(f).exists()]
    if missing:
        raise SystemExit(f"Not there yet: {', '.join(missing)}")
    texts = []
    for folder, files in FOLDERS.items():
        place = OUT / folder
        place.mkdir(exist_ok=True)
        for name in files:
            source = find(name)
            if source.suffix == ".md" and "✎" in source.read_text(encoding="utf-8"):
                print(f"  Still to fill in: {source.name}")
            if source.suffix == ".md" and CHROME.exists():
                texts.append((source, place / f"{source.stem}.pdf"))
            else:
                shutil.copy2(source, place / source.name)
        print(folder, len(files))
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda pair: to_pdf(*pair), texts))


if __name__ == "__main__":
    main()
