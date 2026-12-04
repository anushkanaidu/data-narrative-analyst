# Reflection — Data-to-Narrative Analyst

**ARIN 5530 Final Project | Anushka Naidu**

> ⚠️ **Draft.** Fill in the parts marked TODO after running `evaluate.py`, and rewrite anything that doesn't sound like you.

## What I built and why

I built an analyst that takes a CSV, writes its own SQL, checks the results, and writes a short executive summary. I wanted to work on the gap between correct statistics and summaries people can actually use. In my RAG assignment, Buddy sometimes gave confident wrong answers when it was missing information. I expected the same problem with numbers, so I made the rule that the LLM can write the words and the queries, but every number has to come from a query result.

## What worked

TODO: Use your results. For example:
- How often the SQL ran the first time vs. needed a retry
- How many made-up numbers the grounding check caught (first drafts vs. final summaries)
- Which question types were easiest

The part I'm most happy with is the trace. Being able to run `replay.py` and get the same results without calling the LLM made the system feel trustworthy, not just impressive.

## What was harder than I expected

TODO: Pick what actually happened. Possible points:
- The grounding check rejected numbers the LLM calculated correctly on its own (like the difference between two groups). I had to decide between strict and flexible, and I chose strict.
- "Which" questions: the SQL sometimes returned the right number but not the group name.
- Missing values: questions about NULLs need `COUNT(*) - COUNT(column)`, and models often miss this.

## Trade-offs I made

- **SQL instead of Python execution:** much safer and simpler, but no regressions or hypothesis tests.
- **Deterministic checks instead of LLM self-evaluation:** cheaper and repeatable, but they only check that a number *exists* in the results, not that it is used correctly.
- **Three findings at most:** easier to read, but some results get left out.
- **DuckDB lockdown instead of Docker:** easy to install, but weaker isolation than a container.

## Limitations

- The test set is small (20 questions) and uses clean public datasets.
- One table at a time, no joins.
- A real number can still be attached to the wrong claim in the summary.
- I tested one model at temperature 0, and each question once.

## What I would do next

- Check that each number is attached to the right group (claim-level grounding, not just number-level).
- Allow simple calculations through a small, safe calculator tool, so the LLM doesn't have to do math in its head.
- Test on messier real-world data with multiple tables.
- Compare `gpt-oss-20b` with a larger model on the same 20 questions to see the cost/quality trade-off.

## What I learned

TODO: Your own words. A starting point: Before this course, I thought of an LLM application as mostly a good prompt. This project showed me that the harness, meaning the safety checks, retries, budget, validation, and logging, is where most of the reliability comes from. My biggest takeaway is that the most important design question is not "what can the LLM do?" but "what should I *not* trust it to do, and how do I check that part?"
