# Pramaan: answers with the page to prove it

An AI assistant that answers questions about a document, shows the page each answer came from, and says so when the document does not contain the answer. It runs entirely on a laptop with 8 GB of memory. No paid service, no cloud model.

![The assistant with an answer and the marked page](docs/screenshot.jpg)

*Pramaan* (प्रमाण) is Hindi and Sanskrit for proof. Built for the Reducate.ai / Planto.ai AI and Data Science Intern assignment, December 2026. It is not a product of either company.

## Run it

**1. Install the two things it needs**

- [Python 3.10 or newer](https://www.python.org/downloads/)
- [Ollama](https://ollama.com/download), which runs the models on your computer. Open it once after installing.

**2. Get the code and start it**

```bash
git clone https://github.com/Kapurrrishabh/on-device-ai-assistant.git
cd on-device-ai-assistant
./run.sh
```

On Windows, use `py run.py` instead of `./run.sh`. Without git: **Code → Download ZIP** on this page.

That one command installs six Python packages, downloads two models (2.2 GB together), reads the 157-page document and opens http://127.0.0.1:8000 in the browser. How long the download takes depends on your connection. Everything else took less than a minute on the test laptop. Later starts take a few seconds and need no internet.

**To download the models yourself first** (optional, `run.sh` does the same):

```bash
ollama pull qwen3.5:2b-q4_K_M
ollama pull embeddinggemma:300m-qat-q8_0
```

## Ask a question

Type it into the box and press Enter. Try these three:

- *How many credits is the Operating Systems course?*
- *How many students should one faculty mentor and one senior student buddy each look after?*
- *What is the hostel fee per semester?* (this is not in the document)

Click a page number under an answer to see the original page with the evidence in yellow. Each question is answered on its own, so name the course or semester you mean.

| Label | What it means |
|---|---|
| **Supported** | Every statement passed the check against its page |
| **Partially supported** | Something is missing, marked or interpreted. Look at the page |
| **Not found** | The document does not seem to contain the answer |

## The problem

A university has rules, curricula and handbooks with hundreds of pages. Search finds words, not answers. Chat assistants give answers, but they can invent them, and the text goes to somebody else's computer. Pramaan gives the answer **and** the page, on your own machine.

## How it works

```mermaid
flowchart TB
  A[PDF: pages and tables] --> B[(Passages and index)]
  B --> S[Search the best passages]
  Q[Your question] --> S
  S --> M[Qwen3.5 2B drafts an answer<br>and cites passages]
  M --> K[Checker, plain code:<br>numbers, names, words]
  K -->|supported| R[Answer with pages]
  K -->|no support| N[Not found]
  S -->|nothing similar| N
```

1. **The model never sees a page number.** It cites passages, and code turns those into pages. So it cannot invent a page.
2. **Plain code checks every sentence.** Numbers and names must stand in the cited passage. What has no support is marked or withheld.
3. **"Not found" is a proper answer,** not an error.

More: [ARCHITECTURE.md](ARCHITECTURE.md)

## Model and technology

| | Choice | Why |
|---|---|---|
| Language model | **Qwen3.5 2B**, 4 bit (`qwen3.5:2b-q4_K_M`), Apache 2.0 | Tied for best of four models tested on this task, and the fastest and smallest |
| Its size | **2.27 billion parameters**, 1.88 billion of them used here (the picture part is not) | Read from the model files, not from the name. The limit is 4 billion |
| Embeddings | EmbeddingGemma 300M | 0.4 GB, runs in the same Ollama |
| Program | Python, FastAPI, PyMuPDF, NumPy | No database, no PyTorch, no build step |

The program reads the parameter count at every start. It refuses models with 4 billion or more, cloud models, and any model server that is not on this computer. The comparison of the four models: [docs/RESEARCH_AND_ARCHITECTURE.md](docs/RESEARCH_AND_ARCHITECTURE.md).

## Hardware

| | Needed | Tested on |
|---|---|---|
| Memory | 8 GB | MacBook, Apple M2, 8 GB. Highest use 3.1 GB for everything together |
| Disk | about 3 GB free | |
| Graphics card | none | |
| System | macOS, Windows or Linux | **macOS only.** Windows and Linux should work, but were not tested |

## How good is it?

25 questions about the curriculum: 10 easy, 10 hard, 5 whose answer is not in it. Every answer was compared with the PDF one by one, with the help of an AI tool. A point needs all facts and nothing misleading.

| | Before: 5 passages (in use) | After: 8 passages |
|---|---:|---:|
| Easy questions fully correct | 9 of 10 | 8 of 10 |
| Hard questions fully correct | 4 of 10 | 3 of 10 |
| Missing answers recognised | 5 of 5 | 5 of 5 |
| Answers made up for those five | 0 | 0 |
| Answers with a wrong or unsupported statement | 7 of 20 | 8 of 20 |
| of these, without a warning | 2 of 20 | 3 of 20 |
| Citations that really stand on the page | 36 of 36 | 31 of 31 |
| Average time for an answer | 3.1 s | 4.3 s |
| Highest memory use | 2.8 GB | 3.0 GB |

**The one change made it worse, so it was not kept.** Eight passages found more of the right pages, but more text distracted the small model.

**How to read this:** good at finding a fact and showing the page, weak at comparing or adding up several facts. For those questions, look at the page before you rely on the answer.

A larger model, Granite 4.0 Micro, was tried as a declared follow-up. It got 6 of 10 hard questions right and needed 5.9 s for an answer.

[Before and after](evaluation/comparison_report.md) · [The three worst failures](evaluation/failure_analysis.md) · [Every question and answer](evaluation/evaluation_workbook.xlsx)

## Use another document

- **In the browser:** click **Use another PDF**.
- **For good:** put the file into `data/documents/`, copy `.env.example` to `.env`, and set `PRAMAAN_DOCUMENT` to its path.

The PDF needs real text. Scans have to go through text recognition first.

## Repeat the evaluation and the experiment

Start the assistant once first, so that the models are there. On Windows, write `.venv\Scripts\python` instead of `.venv/bin/python`.

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q                                           # 63 tests, no model needed
.venv/bin/python -m evaluation.run --name baseline_results              # 25 questions with 5 passages
.venv/bin/python -m evaluation.run --name optimised_results --top-k 8   # the same with 8 passages
.venv/bin/python -m evaluation.report                                   # table and workbook
```

Each run takes a few minutes and overwrites the stored results. The scores in `evaluation/manual_review.json` belong to the stored answers. If your answers differ, read them again.

The questions are in `evaluation/build_questions.py`, the meaning of every number in `evaluation/metrics.py`.

## What is in here

| Folder | Content |
|---|---|
| `app/` | The assistant |
| `evaluation/` | Questions, results, comparison, failures |
| `university_research/` | 25 private universities in India, scored from public sources: [workbook](university_research/university_scores.xlsx), [top five](university_research/top_five_summary.md), [method](university_research/methodology.md) |
| `pitch/` | Script, storyboard, [text of the demo video](pitch/demo_transcript.md) and recording guide |
| `reports/` | [Plan for week one](reports/week_one_plan.md), [experiment log](reports/experiment_log.md) |
| `docs/` | Research, sources, problems and fixes, acceptance gates |
| `tests/` | Tests |

## Limits

- **Questions that need several facts at once** are its weak spot.
- **"Supported" is a strong filter, not a proof of meaning.** It says that numbers, names and most words of a statement stand in the cited passage.
- One document at a time, one question at a time, tested in English only.
- Pictures and scanned pages are not read.
- 25 questions about one document are a small test.

## Next

1. Carry the last heading of a page over to the next page. This caused the worst failure.
2. Let code, not the model, compare numbers and find the largest.
3. Split a comparison into single questions.
4. Several documents at once, Hindi, and a larger test with questions from university staff.

## AI tools used

Claude Code (Claude Opus 5.6, with Claude Sonnet for web research) wrote most of the code, the tests, the first version of the 25 questions and the documents, and recorded the demo video. The voice in that video is computer generated with [Kokoro](https://github.com/hexgrad/kokoro), an open-source model. No cloud AI is part of the product.

## Rights

The curriculum in `data/documents/` is an unmodified copy of a public file by AICTE, kept so that the results can be repeated. Copyright remains with AICTE.
