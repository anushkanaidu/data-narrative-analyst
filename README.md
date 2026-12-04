# Data-to-Narrative Analyst

**ARIN 5530 Final Project · Anushka Naidu · Seattle University, MS in Data Science**

An LLM analyst that turns a CSV into a short executive summary. It writes its own SQL, runs it in a sandbox, checks the results, and **only reports numbers that it can verify**.

## Why

LLMs often make up numbers in summaries. In this project the LLM writes the queries and the words, but every number in the summary has to come from a real query result. Every step is saved so anyone can re-run it.

## How it works

```mermaid
flowchart LR
    A[CSV] --> B[Profile data]
    B --> C[LLM writes SQL]
    C --> D{Safety check}
    D -- blocked --> C
    D --> E[Run in DuckDB sandbox]
    E -- error --> C
    E --> F[LLM writes summary]
    F --> G{Numbers match results?}
    G -- no --> F
    G -- yes --> H[Executive summary]
    C & E & F -.-> T[(Replayable trace)]
```

**Harness features (Week 6):**

| Feature | What it does |
|---|---|
| Structure | Every LLM reply is validated with a Pydantic schema |
| Retries | Exponential backoff; errors are sent back to the LLM to fix |
| Budget | Max 25 LLM calls and 60k tokens per run |
| Safety | Only read-only `SELECT` queries; DuckDB has no file or network access |
| Fallback | Switches to a backup model after 3 failures in a row |
| Observability | Every step is saved to a JSON trace that `replay.py` can re-run |

## Results

> TODO: fill in after running `python evaluate.py`

| Measure (20 questions) | Result |
|---|---:|
| Queries that ran | _/20 |
| Correct answers | _/20 |
| Made-up numbers (before → after guardrail) | _ → _ |
| Average time per question | _ s |
| Total cost | $_ |

## How to run

```bash
pip install -r requirements.txt
cp .env.example .env        # add your GROQ_API_KEY
```

```bash
python analyst.py data/tips.csv                     # analyst picks its own questions
python analyst.py data/tips.csv "Which day has the highest average tip?"
python replay.py traces/<run_id>.json               # re-run a saved trace
python evaluate.py                                  # run the 20-question evaluation
streamlit run app.py                                # web app
pytest -q                                           # tests (no API key needed)
```

## Files

| File | Purpose |
|---|---|
| `analyst.py` | Main pipeline |
| `harness.py` | Retries, budget, safety, fallback, logging |
| `validators.py` | Number and data checks |
| `replay.py` | Re-runs a saved trace |
| `evaluate.py` | Evaluation |
| `app.py` | Streamlit app |
| `data/` | Titanic, Tips, Penguins datasets |
| `tests/` | Test questions and unit tests |
| `DETAILS.md` | Design decisions, trade-offs, and full evaluation |
| `REFLECTION.md` | Reflection |

## Tech

Python · Groq (`gpt-oss-20b`) · DuckDB · Pydantic · Streamlit
