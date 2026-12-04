# Data-to-Narrative Analyst — Project Details

**Final Project — ARIN 5530: Generative AI and Large Language Models | Fall 2026**  
**Anushka Naidu | Seattle University | MS in Data Science**

## 1. Project Overview

The Data-to-Narrative Analyst takes a CSV file, writes and runs its own SQL queries, checks the results, and writes a short executive summary that a busy manager can read in under a minute.

I chose this project because of something I noticed during the course. In Week 3 we learned that LLMs hallucinate, and numbers are one of the easiest things for them to get wrong. An LLM can write a confident summary like "Sunday tips average $4.10" when the real number is $3.26. If someone makes a decision from that summary, the mistake is invisible.

My background is in psychology, so I also cared about the other side of the problem: even correct numbers are not useful if the summary is too long or too technical to read. I wanted to build something that is strict about the numbers and still easy for a human to understand.

The main idea is simple: **the LLM is allowed to write the queries and the words, but it is not allowed to make up the numbers.** Every number in the summary has to come from a query result, and every query is saved so anyone can re-run it.

This project combines **prompting** (Layer 1) and **harness engineering** (Layer 3) from the Four-Layer Framework.

## 2. How It Works

**CSV → Profile → Plan → Write SQL → Safety check → Execute → Validate → Summarize → Grounding check → Trace**

```mermaid
flowchart LR
    A[CSV file] --> B[Profile dataset<br/>DuckDB, no LLM]
    B --> C{Question given?}
    C -- no --> D[LLM plans 3 questions]
    C -- yes --> E
    D --> E[LLM writes SQL]
    E --> F{Safety check<br/>read-only SELECT?}
    F -- blocked --> E
    F -- ok --> G[Run in locked DuckDB sandbox<br/>timeout + row limit]
    G -- error / empty --> E
    G --> H[Sanity checks<br/>empty, NULL, small groups]
    H --> I[LLM writes summary<br/>max 3 findings]
    I --> J{Every number<br/>in the results?}
    J -- no --> I
    J -- still no after 3 tries --> K[Flag for human review]
    J -- yes --> L[Executive summary]
    K --> L
    E & G & I & J -.-> T[(Trace JSON<br/>replayable)]
```

1. **Profile:** The dataset is loaded into an in-memory DuckDB table. Plain SQL (not the LLM) describes each column: type, missing values, min/max/mean, or the top categories.
2. **Plan:** If the user doesn't ask a question, the LLM picks 3 questions a manager would care about.
3. **Write SQL:** The LLM writes one DuckDB `SELECT` query per question and returns it as JSON.
4. **Safety check + Execute:** The query is checked, then run in a locked-down sandbox. If it is blocked, fails, or returns nothing, the reason goes back to the LLM and it tries again (up to 3 times).
5. **Validate:** Deterministic checks look for empty results, all-NULL results, and small groups.
6. **Summarize:** The LLM writes a headline, at most 3 findings (finding + number + "so what"), and caveats.
7. **Grounding check:** Every number in the summary is compared to the query results. If a number isn't there, the summary is rewritten. If it still fails after 3 tries, the summary is flagged for human review instead of being hidden.
8. **Trace:** Every step is saved in `traces/<run_id>.json`, and `replay.py` can re-run it.

| Component | Implementation |
|---|---|
| Interface | Command line (`analyst.py`) and Streamlit (`app.py`) |
| Framework | Python, no agent framework |
| Query engine / sandbox | DuckDB (in-memory, external access disabled) |
| LLM | Groq `openai/gpt-oss-20b` |
| Fallback LLM | Groq `openai/gpt-oss-120b` |
| Structured output | Groq JSON mode + Pydantic schemas |
| Temperature | 0 |
| Test data | Titanic, Tips, and Palmer Penguins (public seaborn datasets) |

## 3. The Harness

I built the harness around the six components from the Week 6 lecture "What is a Harness?" The flow follows the lecture's conceptual harness: **safety → retry → structure → evaluate → log**.

| Harness component (Week 6) | What I implemented | File |
|---|---|---|
| **Structure** | Every LLM reply must match a Pydantic schema (`Plan`, `SQLAnswer`, `Summary`). If it doesn't, the validation error is sent back to the model. | `harness.py`, `analyst.py` |
| **Retries** | Exponential backoff with jitter (1s, 2s, ...), up to 3 attempts per LLM call. A separate fix-and-retry loop sends SQL errors back to the model. | `harness.py`, `analyst.py` |
| **Budget** | Each run is capped at 25 LLM calls and 60,000 tokens. Cost is estimated from Groq's prices and saved in the trace. | `harness.py` |
| **Safety** | Only a single read-only `SELECT`/`WITH` query on the dataset table is allowed. On top of that, DuckDB runs with external access disabled and a locked configuration, plus a 10-second timeout and a 50-row limit. | `harness.py`, `analyst.py` |
| **Fallback** | A circuit breaker switches to the backup model after 3 failed calls in a row. | `harness.py` |
| **Observability** | Every LLM call, SQL query, result, warning, and check is logged with timing to a JSON trace. | `harness.py`, `replay.py` |

I also used two ideas from later lectures:

- **Self-evaluation (Week 6):** Instead of asking the LLM to check itself, I used deterministic checks. This is the most important design choice in the project, and I explain it in Section 5.
- **Human-in-the-loop (Week 6) and audit trails (Week 10):** If a number can't be verified, the summary says so clearly ("Needs human review"), and the trace works as an audit trail.

## 4. Deterministic Guardrails

All of these checks are in `validators.py`. None of them use an LLM, so they give the same answer every time.

| Guardrail | What it checks | What happens if it fails |
|---|---|---|
| Number grounding | Every number in the summary must match a query result (rounding allowed, and 38.4% can match 0.384) | Summary is rewritten, then flagged for human review |
| Empty / NULL result | The query returned no usable data | SQL is rewritten |
| Small sample | A group used for an average has fewer than 10 rows | A caveat is added to the summary |
| Readability | No sentence over 25 words | Summary is rewritten (soft rule) |
| Schema check | The query only uses the dataset table (wrong column names are caught by DuckDB) | Error goes back to the LLM and the query is rewritten |

## 5. Design Decisions and Trade-offs

**SQL only, not Python code execution.** My original idea included running LLM-written Python. I decided to use SQL only, because a single `SELECT` query is much easier to make safe than arbitrary Python code. DuckDB can still do averages, medians, percentiles, and correlations. The trade-off is that the analyst can't run more advanced statistics like regressions or hypothesis tests.

**Deterministic checks instead of LLM self-evaluation.** I could have asked a second LLM call to review the summary. But that would mean using an LLM to catch LLM mistakes, and it would add cost and its own hallucinations. Comparing numbers to the query results is cheap, fast, and always gives the same answer. The trade-off is that the check is strict: it rejects numbers the LLM calculated itself, like a difference between two groups, even when the math is right. I chose strict on purpose, because a false alarm is better than a wrong number in an executive summary.

**Two layers of SQL safety.** The regex guard in `check_sql()` blocks dangerous keywords and unknown tables, but regex can be tricked. That's why DuckDB is also locked down, so even if a query got past the guard, it couldn't read files or reach the internet. A test in `tests/test_harness.py` checks the sandbox on its own.

**A DuckDB sandbox instead of Docker.** A container would be stronger isolation, but it would make the project harder to install and run. For read-only SQL on one in-memory table, I think DuckDB's own settings are enough.

**Small, cheap model with a fallback.** I used `gpt-oss-20b` on Groq because it is fast and cheap (about $0.075 per million input tokens), and I already used Groq in my RAG assignment. The circuit breaker switches to the larger `gpt-oss-120b` only if the small model keeps failing.

**At most 3 findings.** Based on what I know about working memory from psychology, I limited the summary to 3 findings, each with one number and one "so what." The trade-off is that some interesting results get left out.

**Temperature 0.** This makes the SQL more repeatable, but it doesn't guarantee identical output. The trace is what makes a run reproducible, not the temperature.

## 6. Evaluation

> ⚠️ **TODO (Anushka):** Run `python evaluate.py` and fill in the tables below from `results/eval_summary.csv` and `results/eval_results.csv`.

I created 20 questions across the three datasets: simple statistics, filters, counts, group comparisons, missing values, and derived values like percentages and correlation. I computed the expected answer for each question with my own reference SQL, so the expected values are exact. The full set is in `tests/questions.csv`.

I measured:

- **Execution success:** the analyst produced a query that ran.
- **Answer accuracy:** the query result contains the expected value (and the right group for "which" questions).
- **Summary accuracy:** the final summary states the expected value.
- **Ungrounded numbers before vs. after the guardrail:** The first draft of each summary is what the system would produce with no grounding check. I compare it with the final summary.
- **Retries, latency, tokens, and cost.**

### Results

| Measure | Result |
|---|---:|
| Execution success | _/20 |
| Answer accuracy (query result) | _/20 |
| Summary accuracy | _/20 |
| Ungrounded numbers — first drafts (no guardrail) | _ |
| Ungrounded numbers — final summaries | _ |
| Average SQL attempts | _ |
| Average latency per question | _ s |
| Total cost for 20 questions | $_ |

### By question type

| Type | n | Answer accuracy | Notes |
|---|---:|---:|---|
| simple | 4 | _ | |
| filter | 6 | _ | |
| count | 3 | _ | |
| group | 3 | _ | |
| nulls | 2 | _ | |
| derived | 2 | _ | |

### Examples

> ⚠️ **TODO:** Pick 2–3 interesting rows from `results/eval_results.csv`. Good ones to show: a question where the SQL needed a retry, a summary where the grounding check caught a made-up number, and any question the analyst got wrong.

The executive summaries from the autonomous runs (no question given) are in `results/example_summaries.md`.

## 7. Reflection and Limitations

My full reflection is in `REFLECTION.md`.

Main limitations:

- The grounding check confirms that a number came from a result, but not that it's the *right* number for the claim. A summary could still attach a real number to the wrong group.
- 20 questions on three clean, small public datasets is a small test. Real business data is messier.
- The analyst works on one table at a time and can't do joins across files.
- Answer accuracy checks whether the expected value appears anywhere in the result, so a large result table could match by chance.

## 8. How to Run

```bash
conda create -n narrative python=3.11 -y
conda activate narrative
pip install -r requirements.txt
```

Create a `.env` file with your own Groq API key:

```env
GROQ_API_KEY=your_api_key_here
```

Then run:

```bash
pytest -q                                        # offline tests (no API key needed)
python analyst.py data/tips.csv                  # autonomous: analyst picks 3 questions
python analyst.py data/tips.csv "Which day has the highest average tip?"
python replay.py traces/<run_id>.json            # re-run a saved trace (no API key needed)
python evaluate.py                               # full evaluation, results saved in results/
streamlit run app.py                             # web interface
```

### Example: replaying a trace

```text
$ python replay.py traces/20261205-101500-a1b2c3.json
[MATCH] Which day has the highest average tip?

Queries reproduced: 1/1
Summary numbers grounded in re-run results: yes
```

## Repository Files

| File/Folder | Purpose |
|---|---|
| `analyst.py` | Main pipeline: profile, plan, SQL, execute, summarize, ground |
| `harness.py` | Harness: structure, retries, budget, safety, fallback, observability |
| `validators.py` | Deterministic guardrails: grounding, sanity checks, readability |
| `replay.py` | Re-runs a saved trace and checks the results match |
| `evaluate.py` | 20-question evaluation and autonomous demo |
| `app.py` | Streamlit interface |
| `data/` | Titanic, Tips, and Penguins CSVs |
| `tests/questions.csv` | Evaluation questions, expected answers, and reference SQL |
| `tests/test_harness.py` | Offline tests with a fake LLM (17 tests) |
| `results/` | Evaluation results and example summaries |
| `traces/` | Saved run traces |

## Conclusion

> ⚠️ **TODO:** Update this after you see your results.

This project helped me see that a harness is not just error handling around an LLM. Most of the reliability came from deciding what the LLM should *not* be trusted to do, and checking those parts with ordinary code.

My biggest takeaway is that **an LLM can be a good analyst if it has to show its work, and the work is checked by something other than the LLM.**

*AI-use note: I used AI assistance while building the code and organizing the documentation. I designed the project, ran the evaluation, and reviewed the results myself.*
