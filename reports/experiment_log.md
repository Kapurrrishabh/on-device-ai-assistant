# Experiment log

Written while the work was going on, 27 December 2026. "Dev" = development questions, separate from the 25 test questions.

| Time | What | Result | Decision |
|---|---|---|---|
| 16:49 | First run of the whole path, Granite 4.0 Micro, 16 dev questions | mean score 0.80 | Several right answers were withheld: repair the checker, not the model |
| 16:52 to 16:59 | Checker: move wrong citations, recognise refusals, names must stand in the passage | 0.90 on dev | kept |
| 16:59 to 17:03 | Four models, same questions, same checker | Qwen3.5 2B 0.90, Granite 0.90, Llama 0.85, Phi-4 mini 0.70 | **Qwen3.5 2B**: as good as the best, fastest, smallest, nothing made up |
| 17:04 | **First baseline**, 25 test questions | 14 of 20 correct, 5 of 5 refused | Found: a name was cut in two (display), and memory grows with each question |
| 17:07 | Longer prompt with ten rules (v2), dev | 0.75, worse | dropped |
| 17:12 | Prompt without example (v3), dev | 0.60, worse. The format of citations was lost | dropped |
| 17:12 | Memory guard: load the model afresh above 3 GB | 1.1 seconds, between questions | kept, applies to all later runs |
| 17:16 | Prompt with an example from another subject (v5), dev | 0.75, worse | dropped |
| 17:18 | Hybrid search (vectors and keywords), dev | 0.85, not better | dropped |
| 17:20 | 8 passages instead of 5, dev | 0.85, not better | see below |
| 17:21 | Passages of 1,400 instead of 900 characters, dev | 0.75, worse | dropped |
| 17:23 | Thinking mode of the model, dev | stopped: the first answer took more than 70 seconds on battery | too slow for a person who waits |
| 17:25 | The 16 dev questions are too easy to tell options apart. Nine harder ones added | baseline 0.61, 8 passages 0.72, hybrid 0.56 | **8 passages** is the one change to test: 0.79 against 0.76 over all 25 dev questions |
| 17:29 | **Final baseline**, 25 test questions, code frozen | same answers as at 17:04 | reproducible |
| 17:32 | **The experiment**: 8 passages instead of 5, nothing else changed | 12 of 20 correct by rule, against 14. Worse | 5 passages stay |
| 17:36 | Declared before it ran: one follow-up, only the model changes to Granite 4.0 Micro (3.4 billion parameters). Expectation: better on hard questions, slower, more memory | 6 of 10 hard questions instead of 4, about twice as slow, memory not higher | Qwen stays the default, Granite is a setting |
| 17:39 | Found while reading the answers: the checker had thrown away right answers (H01, H04) | repaired, 3 new tests, all saved drafts checked again with the same rules | both versions of the results are kept |
| 17:44 | Every answer read against the PDF, stricter than the rule | baseline 13 of 20, eight passages 11, Granite 14 | these are the reported numbers |
| 17:58 to 18:05 | All three runs repeated with the charger plugged in | 25 of 25 answers identical in each run. 3.1 s, 4.3 s and 5.9 s on average instead of 6.5, 9.3 and 12.4 s | these times are reported |
