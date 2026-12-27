# Before and after

**In one sentence:** showing the model more passages found more of the right pages and still made the answers worse, so the product stays as it was; a larger model did better on hard questions, but takes about twice as long.

## How it was measured

- 25 questions about the 157-page AICTE curriculum: 10 easy, 10 hard, 5 whose answer is not in it. Written before the first run and not changed since (fingerprint `a6d731b0ce39f857`).
- One warm-up question, then every question once, with fixed settings. Temperature 0 and a fixed seed: two complete rounds gave 25 of 25 identical answers in each of the three runs.
- **Every answer was compared with the PDF, one by one,** with the help of the AI tool. A full point needs all facts and nothing misleading. That is stricter than the automatic rule: it lowers the baseline from 15 to 13 correct answers.
- Citations are checked against the original PDF and not against our own index.
- Memory is everything together: the assistant and all processes of the model server.
- What each number means: `evaluation/metrics.py`. Every answer: `evaluation_workbook.xlsx`.

## The experiment: 8 passages instead of 5

**Why this change.** In the baseline the search always found a right page, but not always all of them (83%). The question about the highest total failed because one table was missing. Six candidate changes were tried on development questions, never on these 25. Four lost clearly. The two closest also ran on nine harder development questions: over all of them, eight passages came out slightly ahead of five (mean score 0.79 against 0.76), hybrid search behind (0.71).

| Measure | Before (top_k = 5) | After (top_k = 8) |
|---|---:|---:|
| Answers fully correct | 65% (13 of 20) | 55% (11 of 20) |
| &nbsp;&nbsp;easy questions | 90% (9 of 10) | 80% (8 of 10) |
| &nbsp;&nbsp;hard questions | 40% (4 of 10) | 30% (3 of 10) |
| Mean score (part answers count half) | 0.75 | 0.70 |
| Correctly said 'not in the document' | 100% (5 of 5) | 100% (5 of 5) |
| Made up an answer to a question without one | 0% (0 of 5) | 0% (0 of 5) |
| &nbsp;&nbsp;the same in the model's raw draft | 0% (0 of 5) | 0% (0 of 5) |
| Answers with a wrong or unsupported statement | 35% (7 of 20) | 40% (8 of 20) |
| &nbsp;&nbsp;of these, shown as 'Supported' without a warning | 10% (2 of 20) | 15% (3 of 20) |
| Wrongly refused | 0% (0 of 20) | 0% (0 of 20) |
| Citations that really stand on the page | 100% (36 of 36) | 100% (31 of 31) |
| Citations on an expected page | 89% (32 of 36) | 90% (28 of 31) |
| Answers with at least one such citation | 100% (20 of 20) | 100% (20 of 20) |
| An expected page was found by the search | 100% (20 of 20) | 100% (20 of 20) |
| Share of all expected pages found | 83% | 92% |
| Time for an answer, average | 3.1 s | 4.3 s |
| Time for an answer, middle value | 2.6 s | 4.1 s |
| Slowest answer | 6.9 s | 7.5 s |
| Highest memory use, everything together | 2.8 GB | 3.0 GB |

**Result: worse.** The gain is real and visible: more of the right pages (92% against 83%), and two hard questions about contradictions and totals became right (H01, H04). But five other answers became worse. The model mixed Internship II into the answer about Internship I (E03), one list of electives into the other (H05), and a third course into a list of two (H08). It also said that two opposite rules are the same (H03).

**Why.** A model with 2 billion parameters does not ignore what does not belong. Each extra passage is another chance to mix things up. For a model of this size, fewer and better passages beat more passages.

**Decision:** the product keeps five.

**How sure is this?** Two answers difference in 20 are not proof. What I trust more is the pattern: three of the five new mistakes mix two passages with each other.

## The follow-up: a larger model

Declared before it ran, because the failures pointed at reasoning and not at search. Again one change against the baseline: Granite 4.0 Micro with 3.40 billion parameters instead of Qwen3.5 2B. Still below 4 billion.

| Measure | Qwen3.5 2B (baseline) | Granite 4.0 Micro (follow-up) |
|---|---:|---:|
| Answers fully correct | 65% (13 of 20) | 70% (14 of 20) |
| &nbsp;&nbsp;easy questions | 90% (9 of 10) | 80% (8 of 10) |
| &nbsp;&nbsp;hard questions | 40% (4 of 10) | 60% (6 of 10) |
| Mean score (part answers count half) | 0.75 | 0.78 |
| Correctly said 'not in the document' | 100% (5 of 5) | 100% (5 of 5) |
| Made up an answer to a question without one | 0% (0 of 5) | 0% (0 of 5) |
| &nbsp;&nbsp;the same in the model's raw draft | 0% (0 of 5) | 0% (0 of 5) |
| Answers with a wrong or unsupported statement | 35% (7 of 20) | 25% (5 of 20) |
| &nbsp;&nbsp;of these, shown as 'Supported' without a warning | 10% (2 of 20) | 15% (3 of 20) |
| Wrongly refused | 0% (0 of 20) | 0% (0 of 20) |
| Citations that really stand on the page | 100% (36 of 36) | 100% (29 of 29) |
| Citations on an expected page | 89% (32 of 36) | 93% (27 of 29) |
| Answers with at least one such citation | 100% (20 of 20) | 95% (19 of 20) |
| An expected page was found by the search | 100% (20 of 20) | 100% (20 of 20) |
| Share of all expected pages found | 83% | 83% |
| Time for an answer, average | 3.1 s | 5.9 s |
| Time for an answer, middle value | 2.6 s | 5.8 s |
| Slowest answer | 6.9 s | 9.2 s |
| Highest memory use, everything together | 2.8 GB | 3.1 GB |

**Result: better on hard questions (6 instead of 4 of 10), a little worse on easy ones, and about twice as slow.** It solved the contradiction between pages 17 and 18, and the comparison of theory and practical courses.

**Decision:** Qwen3.5 2B stays the default, because most questions are simple and people wait for the answer. For an office that asks hard questions and has time, one line in `.env` switches: `PRAMAAN_LLM_MODEL=granite4:micro`.

## What to be careful about

1. **Small sample.** One question is worth five percentage points. Differences below about 20 points can be chance.
2. **The checker was repaired after the runs.** It had thrown away right answers (H01 in both runs, H04 with eight passages). The saved drafts were checked again with the repaired rules, for all runs alike. The questions were known by then, so this part of the score is not independent. Before the repair the automatic scores were 14 and 12 of 20, so the direction of the result was the same. Files: `runs/first_checker/`.
3. **Times depend on the power supply.** The times here were measured with the charger plugged in, all three runs directly after each other. The first round ran on battery and took 6.5, 9.3 and 12.4 seconds on average, with the same answers. Its files are in `runs/on_battery/`.
4. **The questions were drafted with an AI tool** and checked against the document. Questions from real university staff would be a harder and better test.
