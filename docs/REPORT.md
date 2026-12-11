# Data-to-Narrative Analyst - Report

Generative AI Final Project, Anushka Naidu, Fall 2026

## 1. Overview

This project takes a CSV file, writes and runs its own SQL queries, and writes a short summary a manager could read in under a minute.

I picked this because LLMs often get numbers wrong, and a wrong number in a summary is easy to miss. With my psychology background, I also cared about making the summary short and easy to read. My main rule was: the LLM can write the queries and the words, but every number has to come from a query result.

The project uses prompting and harness engineering from the course.

## 2. How it works

```mermaid
flowchart LR
    A[CSV] --> B[LLM writes SQL] --> C[Run in DuckDB] --> D[LLM writes summary] --> E[Check numbers] --> F[Summary]
```

1. **Profile.** The CSV is loaded into DuckDB, and plain SQL describes each column (no LLM).
2. **Plan.** If no question is given, the LLM picks 3 questions.
3. **Write SQL.** The LLM writes one SELECT query per question.
4. **Run.** The query is checked for safety and runs in a locked DuckDB sandbox. If it fails, the error goes back to the LLM to fix (up to 3 tries).
5. **Summarize.** The LLM writes a headline and up to 3 findings, each with one number and why it matters.
6. **Check numbers.** Code checks that every number in the summary is in the results. If not, the summary is rewritten. After 3 tries it is flagged for human review.
7. **Trace.** Every step is saved to a JSON file in `traces/`.

I used Python, DuckDB, Pydantic, and Groq (`gpt-oss-20b`, with `gpt-oss-120b` as the backup model) at temperature 0.

## 3. The harness

I built the harness around the six parts from the Week 6 lecture:

- **Structure:** every LLM reply has to match a Pydantic schema, and errors go back to the model.
- **Retries:** up to 3 tries per call, waiting longer each time.
- **Budget:** at most 25 LLM calls and 60,000 tokens per run, with cost tracked.
- **Safety:** only one read-only SELECT query is allowed, and DuckDB has file and network access turned off, a 10-second timeout, and a 50-row limit.
- **Fallback:** after 3 failures in a row, it switches to the backup model.
- **Observability:** every call, query, result, and check is saved to a trace file.

The number checks in `src/validators.py` don't use an LLM, so they give the same answer every time. They also warn about empty results and groups with fewer than 10 rows, and flag sentences over 25 words.

## 4. Design decisions and trade-offs

- **SQL only, not Python.** One SELECT query is much easier to make safe than LLM-written Python. The trade-off is no regressions or hypothesis tests.
- **Code checks instead of asking the LLM to check itself.** Comparing numbers to the results is cheap and always gives the same answer. The trade-off is that it is strict: it rejects numbers the LLM calculated on its own, even correct ones. I chose strict because a false alarm is better than a wrong number.
- **Two layers of SQL safety.** A keyword check can be tricked, so DuckDB is also locked down. A test checks the sandbox on its own.
- **DuckDB instead of Docker.** It is easy to install, but weaker isolation than a container.
- **At most 3 findings.** Easier to read, but some results get left out.
- **Small, cheap model.** `gpt-oss-20b` is fast and cheap, and I used Groq in my earlier assignments.

## 5. Evaluation

I wrote 20 questions across the Titanic, Tips, and Penguins datasets: simple stats, filters, counts, group comparisons, missing values, and derived values like a percentage and a correlation. I used these public datasets so anyone can check the answers. I computed each expected answer with my own SQL (in `tests/questions.csv`).

Results:

- Queries that ran: 20/20, all on the first try
- Correct answers: 19/20
- Summaries that stated the right number: 19/20
- Made-up numbers caught by the check: 1 (flagged for review)
- Average time per question: 6.4 seconds
- Total cost for all 20 questions: $0.0051
- The backup model was never needed

Every question type got full marks except derived values (1 of 2). The full results are in `results/eval_results.csv`, and summaries the analyst wrote on its own are in `results/example_summaries.md`.

**The wrong answer (Q10).** The question asked what percentage of the bill the tip is, on average. The analyst divided the average tip by the average bill (15.15%) instead of averaging each bill's tip percentage (16.08%). The number was real, so the check passed it. The check shows where a number came from, not whether the question was answered the right way.

**The flagged summary (Q14).** For the average party size on Saturday, the SQL was right, but the summary had a number that wasn't in the results. It was still there after 3 rewrites, so the summary was flagged for review instead of passed.

## 6. Reflection

**What worked.** The SQL side worked better than I expected. Every query ran on the first try, and a small model was enough when the harness did the checking. The number check also caught one problem and flagged it instead of hiding it.

**What was harder than I expected.**

- A correct number from the wrong formula (Q10) gets past my check, because the check only looks at numbers.
- The rewrite loop didn't always work. In Q14 the model kept the same wrong number for 3 tries. Checking with code worked better than telling the model what not to do.
- The "why it matters" lines can overclaim. One summary said men tip more ($3.09 vs. $2.83), "indicating gender influence." The numbers were right, but the claim goes too far. From psychology, this is the classic correlation-vs-causation mistake, and my number check can't catch it.

**Limitations.** The test set is small (20 questions on clean public data), it works on one table at a time, a real number can still be attached to the wrong claim, and I tested one model, once per question.

**What I would do next.** Check that each number goes with the right group or claim, add a small safe calculator so the LLM doesn't do math itself, test on messier data with multiple tables, and compare models on the same questions.

**What I learned.** Before this course, I thought an LLM app was mostly a good prompt. This project showed me that most of the reliability comes from the harness. The model's SQL was almost always right, and the problems that did happen could only be caught by checks outside the LLM. My biggest takeaway is that the key question is not "what can the LLM do?" but "what should I not trust it to do, and how do I check it?"

*AI-use note: I used AI assistance while building the code and organizing the documentation. I designed the project, ran the evaluation, and reviewed the results myself.*
