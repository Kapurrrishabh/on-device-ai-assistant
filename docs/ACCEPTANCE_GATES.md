# The seven gates

Checked on 27 December 2026. "Passed" is only written where something was run or read.

| Gate | Requirement | State | Evidence |
|---|---|---|---|
| **1 Model** | Fewer than 4 billion parameters | passed | 1,881,825,088 in the file used, 2,274,069,824 for the whole model on Hugging Face |
| | Licence documented | passed | Apache 2.0, read from the model file |
| | Runs locally, no cloud | passed | While answering, the assistant had connections to 127.0.0.1 only. Other addresses and cloud models are refused, with tests |
| | Memory measured, works on 8 GB | passed | Highest value 3.1 GB in the benchmark, on the 8 GB MacBook itself |
| **2 Document** | At least 40 pages, page numbers kept, no broken index | passed | 157 pages. Every passage was compared with the raw text of its page. A damaged index is rebuilt, with a test |
| **3 Assistant** | Questions, pages for every answer, refusals, errors | passed | Three demo questions in the browser, 25 in the benchmark, tests for each kind of error |
| **4 Evaluation** | 10 easy, 10 hard, 5 absent, all run, before and after, three failures | passed | `evaluation/`. **The one change made the result worse.** That is reported as it is |
| **5 Universities** | Exactly 25, private status, criteria, sources, top five, nothing invented | passed | All 25 matched by name and state with the UGC register. 272 of 284 sources confirmed by a script, 12 read by eye. **10 of 25 have gaps in the public evidence** and get no place |
| **6 Pitch** | Script, real application, real numbers | passed | The demo video shows the real program in one uncut piece. All spoken numbers come from the test results. The voice is computer generated and labelled as such |
| **7 Documents** | README works, setup tested, limits written down | passed on this Mac | A fresh copy was ready in 24 seconds with the models already downloaded. **Not tested:** Windows, Linux, and the download of the models on another computer |

## Tests

63 automatic tests pass. No model is needed for them. The workbook with the universities was calculated a second time with another program: 251 formulas, no difference.

## What is weaker than it could be

- 4 of 10 hard questions fully right. The product is good for finding and quoting, not yet for comparing.
- 2 of 20 answers contained a wrong statement and were still labelled "Supported".
- On battery an answer takes about twice as long (6.5 instead of 3.1 seconds on average).
- The 25 questions were drafted with an AI tool.
