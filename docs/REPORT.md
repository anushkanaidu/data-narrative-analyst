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

1. The CSV gets loaded into DuckDB and plain SQL describes each column, so the LLM knows what's in the data.
2. If I don't give it a question, the LLM picks 3.
3. The LLM writes one SELECT query per question.
4. The query is checked for safety and run in a locked DuckDB sandbox. If it fails, the error goes back to the LLM and it tries again (up to 3 times).
5. The LLM writes a headline and up to 3 findings, each with one number and why it matters.
6. Code checks that every number in the summary is in the results. If not, the summary gets rewritten, and after 3 tries it's flagged for review.
7. Every step is saved to a JSON file in `traces/`.

I used Python, DuckDB, Pydantic, and Groq (`gpt-oss-20b`, with `gpt-oss-120b` as the backup model) at temperature 0.

## 3. The harness

I built the harness around the six parts from the Week 6 lecture:

- Structure: every LLM reply has to match a Pydantic schema, and errors go back to the model.
- Retries: up to 3 tries per call, waiting longer each time.
- Budget: at most 25 LLM calls and 60,000 tokens per run, and it tracks cost.
- Safety: only one read-only SELECT query is allowed. DuckDB also has file and network access turned off, a 10-second timeout, and a 50-row limit.
- Fallback: after 3 failures in a row it switches to the bigger model.
- Observability: every call, query, result, and check goes into a trace file.

The number checks in `src/validators.py` don't use an LLM, so they give the same answer every time. They also warn about empty results and groups with fewer than 10 rows, and flag sentences over 25 words.

## 4. Design decisions and trade-offs

- I used SQL only, not LLM-written Python, because one SELECT query is a lot easier to make safe. It means no regressions or hypothesis tests, but averages, medians, and correlations still work.
- I check the numbers with code instead of asking the LLM to review its own summary. It's cheap and gives the same answer every time. It's also strict, so it rejects numbers the LLM worked out itself even when they're right. I was fine with that, since a false alarm is better than a wrong number in a summary.
- SQL safety has two layers. A keyword check can be tricked, so DuckDB is locked down too, and one of the tests checks the sandbox by itself.
- I went with DuckDB's own settings instead of Docker. Docker would isolate it better, but it would make the project harder to set up.
- Summaries have at most 3 findings so they stay short, even if that leaves some results out.
- I used `gpt-oss-20b` because it's fast and cheap, and I'd already used Groq in my earlier assignments.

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

The one wrong answer was Q10. The question asked what percentage of the bill the tip is, on average. The analyst divided the average tip by the average bill (15.15%) instead of averaging each bill's tip percentage (16.08%). The number was real, so the check passed it. The check shows where a number came from, not whether the question was answered the right way.

The summary that got flagged was Q14, the average party size on Saturday. The SQL was right, but the summary had a number that wasn't in the results. It was still there after 3 rewrites, so the summary was flagged for review instead of passed.

## 6. Reflection

The SQL part worked better than I expected. Every query ran on the first try, and I didn't need a bigger model. The number check also caught one problem and flagged it like it was supposed to.

Some things were harder than I expected:

- A correct number from the wrong formula (Q10) gets past my check, because the check only looks at numbers.
- The rewrite loop didn't always work. In Q14 the model kept the same wrong number for 3 tries. Checking with code worked better than telling the model what not to do.
- The "why it matters" lines can overclaim. One summary said men tip more ($3.09 vs. $2.83), "indicating gender influence." The numbers were right, but the claim goes too far. Coming from psychology, that jumped out at me because it's a correlation-vs-causation problem, and my number check can't catch it.

As for limitations, the test set is small (20 questions on clean public data), it works on one table at a time, a real number can still be attached to the wrong claim, and I tested one model, once per question.

Next, I'd want to check that each number goes with the right group or claim, add a small safe calculator so the LLM doesn't do math itself, test on messier data with multiple tables, and compare models on the same questions.

What I learned: Before this course, I thought an LLM app was mostly a good prompt. This project showed me that most of the reliability comes from the harness. The model's SQL was almost always right, and the problems that did happen could only be caught by checks outside the LLM.

*AI-use note: I used AI assistance while building the code and organizing the documentation. I designed the project, ran the evaluation, and reviewed the results myself.*
