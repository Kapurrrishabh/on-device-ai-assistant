# Problems found and what was done

All on 27 December 2026. "Dev" means the 16 development questions, which are separate from the 25 test questions.

| # | Problem | How it showed | Cause | Fix | Proof |
|---|---|---|---|---|---|
| 1 | The "4b" model already on the Mac breaks the rule | `ollama show`: 4.2 billion parameters | The name is rounded | Parameter count is read at every start; 4 billion or more is refused | `test_parameter_limit` |
| 2 | Tables fall apart as plain text | Credits stood alone, without their course | PDF text has no rows | Table rows are written as lines that explain themselves | `test_table_rows_explain_themselves` |
| 3 | A right answer was withheld | Dev D04: "28 lectures and 14 tutorials" was refused | The model cited the wrong passage | The checker moves a citation to the passage that holds, and says so | `test_wrong_citation_is_moved...` |
| 4 | "The passages do not state ..." was shown as an answer | Dev D15 | Only the exact word NOT_FOUND counted as a refusal | Such sentences are recognised as refusals | `test_refusals_look_the_same...` |
| 5 | **A book author was presented as a professor, marked "Supported"** | Dev D15: "The professor at IIT Hyderabad is Jeeva Jose" | Enough words matched the list of textbooks | Names have to stand in the cited passage, like numbers. Answers that are only an interpretation are withheld | `test_a_guess_from_a_book_title_is_withheld`, `test_names_are_checked_like_numbers` |
| 6 | The first version of fix 5 was too strict | Dev D02: a correct "0.5 credit" was refused | It asked for too many shared words | Replaced by the rule about names | `test_other_words_for_the_same_fact_are_fine` |
| 7 | "Prof. Rajat Moona" was cut into two sentences | First baseline run, E07 | A full stop after a title | Titles and initials no longer end a sentence. Display only: the drafts of the model did not change | `test_a_name_with_dots...` |
| 8 | **Memory grew by about 56 MB with every question** | First baseline run: 2.35 GB to 3.75 GB, later 5.9 GB, the Mac began to swap | Ollama's model server keeps every finished prompt, by default up to 8 GB | Above 3 GB the model is loaded afresh after the answer, in about one second | `test_memory_collected_by_the_model_server...` |
| 9 | The example in the prompt leaks into answers | Baseline E06 begins with "The course has 3 credits" | The example looked like a real answer | Four other prompts were tried and all scored worse on dev, so the prompt stayed. Open, see the failure analysis | `evaluation/model_selection/` |
| 10 | In the workbook, missing evidence looked like a zero | Preview of the file | Empty results of formulas are shown as 0 | They now say "not found" | second calculation engine: 251 formulas, no difference |

## Things that went wrong around the work

- The laptop ran on battery, and other programs were busy at times. Early timings are therefore not comparable. All three runs were repeated with the charger plugged in. The answers were identical, and those times are the reported ones. The first round is kept in `evaluation/runs/on_battery/`.
- The app that ran the AI tool was closed once in the middle of the research. The research was continued from its saved state.
