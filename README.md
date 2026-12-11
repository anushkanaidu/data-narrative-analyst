# Data-to-Narrative Analyst

Generative AI Final Project, Anushka Naidu, Seattle University (MS in Data Science)

This is an LLM analyst that takes a CSV file and writes a short summary of what the data shows. It writes its own SQL, runs it, and only reports numbers that it can match to the query results.

## Why I built this

LLMs are good at writing summaries, but they often make up numbers or get them slightly wrong. I wanted to build something where the LLM writes the queries and the words, but every number comes from the data.

## How it works

You give it a CSV and a question, or let it pick 3 questions on its own. The LLM writes a SQL query, the query runs in a read-only DuckDB sandbox, and the LLM writes a short summary from the results. Then plain Python code checks that every number in the summary is in the results. If a number isn't there, the LLM has to rewrite the summary, and if it still can't, the summary is flagged for review. Every step is saved to a trace file.

The code around the LLM handles retries, a call and token budget, SQL safety checks, a backup model, and logging.

## Results

I tested it on 20 questions across the Titanic, Tips, and Penguins datasets. All 20 queries ran on the first try and 19 of 20 answers were correct. It took about 6 seconds per question, and the whole test cost about half a cent. The one wrong answer used the wrong formula for a percentage. More details are in [docs/REPORT.md](docs/REPORT.md).

## How to run

I used Python 3.10 or newer.

```bash
pip install -r requirements.txt
cp .env.example .env      # add your Groq API key
python src/analyst.py data/tips.csv
python src/analyst.py data/tips.csv "Which day has the highest average tip?"
python src/evaluate.py    # runs the 20 test questions
pytest -q                 # tests, no API key needed
```

There are two ways to use it. If you only give it a CSV, it picks 3 questions on its own. If you also give it a question, it answers just that one. Either way, it prints a short summary with the SQL it used, and saves every step to a JSON file in `traces/`. `evaluate.py` saves its results in `results/`.

## Data

The Titanic, Tips, and Penguins datasets are public datasets from the [seaborn-data](https://github.com/mwaskom/seaborn-data) repository.

## Files

- `src/` - the code: `analyst.py` (main code), `harness.py` (retries, budget, safety, backup model, logging), `validators.py` (number checks), `evaluate.py` (runs the test questions)
- `data/` - the three datasets
- `tests/` - test questions and unit tests
- `results/` - my evaluation results
- `docs/REPORT.md` - design, evaluation, and reflection
