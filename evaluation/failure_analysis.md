# The three worst failures, and what comes next

From the baseline, 25 questions, every answer read against the PDF. "Worst" means most harmful to a reader, not lowest score. Page numbers are positions in the PDF.

## 1. Two contradicting numbers for one thing, and no name on them (H03)

| | |
|---|---|
| **Question** | How does the weight of internal assessment and the end semester exam differ between theory and practical courses? |
| **Expected** | Theory: internal 40%, exam 60%. Practical: internal 60%, exam 40% (page 21) |
| **Answer** | "The weightage for Internal assessment is 60% and for End Semester Exam is 40%. For Practical Courses, [the same]. The weightage for Internal assessment is 40% and for End Semester Exam is 60%." Shown as **Supported** |
| **Why it is the worst** | Every number is on the page, so the check passed. A reader cannot tell which pair belongs to theory. There is no warning |
| **Cause** | Two things. *Cutting:* the line "a. For Theory Courses" is the last one on page 20, its values are the first on page 21. Passages never cross a page, so the values arrived without their name. *Checker:* it tests numbers and names, not whether they belong together |
| **What I would fix next** | Repeat the last heading or list label of a page at the start of the next page's first passage, marked as carried over |
| **Done?** | No. It would change the index, and with it every result |

## 2. A confident wrong maximum (H10)

| | |
|---|---|
| **Question** | In the Student Induction Program, which module has the most hours and which modules are given only 6 hours? |
| **Expected** | Physical Health, 51 hours. Six hours: Familiarization, Eminent People, Proficiency Modules, Extra Curricular |
| **Answer** | "The module with the most hours is Creative Practices with 49 hours." Lists Physical Health among those with 6 hours. Shown as Partially supported |
| **Cause** | *Reasoning of the model.* All nine modules were in its passages. It misread a list whose hours stand at the end of long headings |
| **What I would fix next** | Let code do what code does better: collect "name, number" pairs from the passages and let it find the largest |
| **Done?** | No. A larger model was tried instead, see the follow-up in the comparison report |

## 3. A wrong total from a gap nobody mentioned (H04)

| | |
|---|---|
| **Question** | Which semester has the highest total number of credits, and what is that total? |
| **Expected** | Semester III with 27.5 credits (page 25) |
| **Answer** | "The highest total is 23.5 credits, which corresponds to Semester II." It compared four of eight semesters and did not say so |
| **Cause** | *Search.* The table of Semester III was not among the five passages. The model compared what it had |
| **What was tried** | Eight passages instead of five. This question was then answered correctly, but others became worse, see the comparison report |
| **What I would fix next** | Recognise questions about "highest", "all" or "which semesters", and fetch every passage of the same kind for them only |
| **Done?** | Partly tested, not in the product |

## A fourth, which was my own mistake

With eight passages the model wrote for H01: "stated as 55 in one place, 54 in another. Therefore, the document does not state this value consistently." That is exactly right, and **my checker threw it away**, because "does not state" looked like a refusal. The same happened to the right answer for H04, because the word "Passage" counted as an unknown name.

Both rules were repaired and have tests. The saved drafts were then checked again with the repaired rules. **The questions were known by then, so the gain from this repair is not independent evidence.** The results from before the repair are in `runs/first_checker/`.

## What the failures have in common

- **Not one invented answer** to the five questions without an answer, in any run.
- **Not one false page.** Every citation really stands on its page.
- 6 of the 7 baseline answers with a wrong statement are not about finding the page but about **relating several facts**: comparing, choosing the largest, keeping names and numbers together. (The seventh, E06, is the example from the prompt leaking into the answer.)

So the order of work is: labels across pages, then code for comparisons, then a larger model. Better search comes last.
