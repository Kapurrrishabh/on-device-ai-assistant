# Research and choice of architecture

Date: 27 December 2026. Machine: MacBook with Apple M2, 8 GB memory, macOS 26.7.3, Ollama 0.40.26.

## 1. What the assignment asks for

| Part | Requirement | Where it is answered |
|---|---|---|
| A | An open model with fewer than 4 billion parameters, run locally, no paid API, no cloud model | Section 2, `app/ollama.py` checks it at every start |
| A | Questions over one public document of at least 40 pages | AICTE model curriculum for B.Tech AI and Data Science, 157 pages |
| A | Show the page or passage used for each answer | Every answer opens the real page with the evidence marked |
| B | 25 own questions: 10 easy, 10 hard, 5 not in the document | `evaluation/questions.json` |
| B | Accuracy, response time, memory, how often it made something up | `evaluation/comparison_report.md` |
| B | Change one thing, test again, table before and after | the same report |
| B | Three worst failures and the next fix | `evaluation/failure_analysis.md` |
| C | 25 private universities, scored, features explained, top five explained | `university_research/` |
| D | Three minute pitch | `pitch/`, and the demo video in the submission folder |

## 2. The language model

**The parameter count was read from the model files, not from the name.** Two popular choices fail the rule although their names suggest otherwise:

| Model | Name suggests | Real parameters | Allowed |
|---|---|---:|---|
| Qwen3.5-4B | 4B | 4.66 billion on Hugging Face, 4.21 billion in Ollama without the picture part | no |
| Gemma 4 E2B | 2B | 5.12 billion | no |
| Gemma 3n E2B | 2B | 5.44 billion | no |

### Four allowed models, compared on this Mac

Same prompt, same passages, same 16 development questions (10 answerable, 6 not). These questions are separate from the 25 test questions.

| | **Qwen3.5 2B** | Granite 4.0 Micro | Llama 3.2 3B | Phi-4 mini |
|---|---:|---:|---:|---:|
| Parameters, whole model (Hugging Face) | 2.27 billion | 3.40 billion | 3.21 billion | 3.84 billion |
| Parameters used here (Ollama, text part) | 1.88 billion | 3.40 billion | 3.21 billion | 3.84 billion |
| Licence | Apache 2.0 | Apache 2.0 | Llama 3.2 Community | MIT |
| Compression | Q4_K_M | Q4_K_M | Q4_K_M | Q4_K_M |
| Longest input the model supports | 262,144 tokens | 131,072 | 131,072 | 131,072 |
| Mean score on answerable questions | **0.90** | **0.90** | 0.85 | 0.70 |
| Answerable questions wrongly refused | **0** | **0** | 1 | 3 |
| Made something up in its raw draft (of 6) | **0** | 1 | **0** | **0** |
| Median time for an answer | **2.8 s** | 4.1 s | 3.5 s | 4.1 s |
| Peak memory, everything together | **2.4 GB** | 3.0 GB | 2.9 GB | 3.5 GB |

Raw data: `evaluation/model_selection/`. Times are from one session on battery with other programs open. They show the order, not exact values.

**Chosen: Qwen3.5 2B (`qwen3.5:2b-q4_K_M`).** It ties for the best answers, made nothing up, and was the fastest and smallest. On an 8 GB machine the spare gigabyte matters more than a larger model. Sixteen questions are a small sample: Granite 4.0 Micro is an equal second and works by changing one setting.

## 3. The embedding model

| | EmbeddingGemma 300M | nomic-embed-text v1.5 | all-MiniLM-L6 | Qwen3-Embedding 0.6B |
|---|---|---|---|---|
| Download (Ollama) | 338 MB (8 bit) | 274 MB | 46 MB | 639 MB |
| Runs through Ollama | yes | yes | yes | yes |

**Chosen: EmbeddingGemma 300M, 8 bit.** It needs about 0.4 GB, loads next to the language model, and found an expected page for all 10 answerable development questions. The other three were compared on paper only and were not measured here.

## 4. The rest of the stack

| Decision | Chosen | Looked at | Why |
|---|---|---|---|
| Model server | Ollama | llama.cpp directly | One installer for macOS, Windows and Linux, runs llama.cpp inside. Reviewers often have it already |
| Embeddings | Ollama | Sentence Transformers | Saves PyTorch, a download of more than a gigabyte |
| Search index | NumPy | FAISS, Chroma, SQLite | 376 passages. An exact search takes 0.6 milliseconds (measured), and there is no database to install |
| PDF | PyMuPDF | pypdf | Positions of words, table detection and page pictures from one package |
| Interface | FastAPI and one plain web page | Streamlit | Can show the real PDF page with the evidence marked, uses about 60 MB, loads nothing from the internet |

Six Python packages in total. No PyTorch, no database, no build step.

## 5. Three ideas that shaped the design

1. **The model never sees a page number.** It cites passage numbers, and code turns those into pages. A page number therefore cannot be invented.
2. **Every sentence is checked by plain code.** Numbers and names in a sentence must stand in the cited passage. If the model cites the wrong passage, the checker moves the citation. If nothing supports the sentence, it is marked or withheld.
3. **Saying "not in the document" is a result.** There are three ways to get there: nothing similar was found, the model says so, or its answer fails the check.

Sources: `docs/RESEARCH_SOURCES.md`.
