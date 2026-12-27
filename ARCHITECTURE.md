# How Pramaan works

*Pramaan* (प्रमाण) is Hindi and Sanskrit for proof. Everything below runs on one laptop.

```mermaid
flowchart LR
  subgraph once [Once for each document]
    A[PDF] --> B[Read pages<br>text, tables, positions]
    B --> C[Cut into passages<br>never across a page or a course]
    C --> D[Embeddings<br>EmbeddingGemma 300M]
    D --> E[(Index on disk<br>JSON and NumPy)]
  end
  subgraph each [For each question]
    Q[Question] --> F[Search<br>best passages]
    E --> F
    F -->|nothing similar| N[Not found]
    F --> G[Qwen3.5 2B<br>drafts an answer<br>cites passage numbers]
    G --> H[Checker, plain code<br>numbers, names, words]
    H -->|no support| N
    H --> I[Answer with pages]
    I --> J[Real PDF page<br>evidence marked]
  end
```

## From a question to an answer

| Step | What happens | File |
|---|---|---|
| 1 | The question becomes a vector. The most similar passages are looked up | `app/retrieval/search.py` |
| 2 | If even the best match is below 0.30, the model is not asked. Answer: not found | `app/generation/answer.py` |
| 3 | The model gets the passages, numbered, and the rules. It never sees a page number | `app/generation/prompt.py` |
| 4 | Each sentence of its draft is checked against the passage it cites: every number and every name must stand there, and at least half of the meaningful words | `app/generation/verify.py` |
| 5 | A citation that does not hold is moved to the passage that does. The reader is told | the same |
| 6 | Sentences without support are marked. If nothing holds, or the answer is only an interpretation, it is withheld | the same |
| 7 | Passage numbers become page numbers. The page is drawn from the original PDF with the evidence in yellow | `app/main.py` |

The three labels a reader sees: **Supported** (every statement passed), **Partially supported** (something is missing, marked or interpreted), **Not found**.

## Reading the document

- **Page by page**, with the position of every line. The number printed on a page is one lower than its place in the PDF, so both are kept and shown.
- **Tables** become lines that explain themselves: `Course Code: PC208 | Course Title: Machine Learning | Semester: IV | Credits: 3`. Read as plain text, a table falls apart into single numbers.
- **Running headers** and page numbers are found by repetition and removed.
- **Passages** are at most 900 characters with 150 characters of overlap. They never cross a page, so each has one true page number, and never cross a course, so the course name is always right.
- **The same text on several pages** is stored once with all its pages.
- The index is saved under a fingerprint of the document and the settings. A restart reuses it. A damaged one is noticed and built again.

## Staying on the laptop

| Rule | How it is enforced |
|---|---|
| Only a model on this computer | An address other than 127.0.0.1 is refused at start |
| Fewer than 4 billion parameters | Read from the model file at every start. 4 billion or more, or unknown: refused |
| No cloud model | Names and entries that point to a remote server are refused |
| Nobody else on the network can open the page | The server listens on 127.0.0.1 only and checks the host name |
| The page loads nothing from the internet | No outside fonts, scripts or statistics. A security header forbids it |

The internet is needed twice: to install the software and to download the models. After that it can be switched off.

## Living with 8 GB

- One question at a time. One language model and one small embedding model, both loaded for 15 minutes after use.
- **A finding from the first benchmark:** Ollama's server keeps every finished prompt in memory, by default up to 8 GB. With this model that was about 56 MB for each question, from 2.35 GB to 3.75 GB over 25 questions. Above 3 GB the assistant therefore loads the model afresh right after an answer. That takes about one second, while the user is reading.

## When something goes wrong

| Problem | What the user sees |
|---|---|
| Missing, damaged, locked or empty PDF, or a scan without text | A sentence that names the problem and the way out |
| Ollama not running, model not installed | The exact command to run, and a button to try again |
| Model too slow or gone during an answer | A message. The next question works again |
| Embedding fails | A message. No half-built index is kept |
| Nothing relevant, or a question outside the document | Not found, without a guess |

Each row has a test in `tests/`.

## What was left out on purpose

- **Memory of earlier questions.** Each question stands alone, because a wrong guess about "it" would look like a wrong fact.
- **A second model as a judge.** It would double memory and time. Plain code can be explained line by line.
- **Vector database, agents, frameworks.** 376 passages do not need them.
