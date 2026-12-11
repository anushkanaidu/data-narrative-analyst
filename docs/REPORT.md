# Data-to-Narrative Analyst – Final Project Report

**Anushka Naidu | Generative AI | Fall 2026**

## 1. Project Overview

For my final project, I built a Data-to-Narrative Analyst that takes a CSV file, generates and executes SQL queries, and converts the results into a short, easy-to-understand summary.

One of the reasons I chose this project was because LLMs are not always reliable when working with numbers. Coming from a psychology background, I was also interested in how we can present data without overwhelming the reader with too much information.

The main idea was to let the LLM generate queries and explain the results, but make sure that every number it reports comes from an actual query result. For this project, I used prompting and harness engineering, two concepts we learned in this course.

## 2. How It Works

**Architecture:** CSV File → Data Profiling → SQL Generation → DuckDB Execution → Summary Generation → Numerical Validation → Final Summary

```mermaid
flowchart TD
    A[CSV file] --> B[LLM writes SQL]
    B --> C[Safety check and run in DuckDB]
    C -- error --> B
    C --> D[LLM writes summary]
    D --> E{Numbers in results?}
    E -- no, retry --> D
    E -- yes --> F[Final summary]
    E -- still no after 3 tries --> G[Flag for review]
```

The harness handles structured outputs, retries, budget, fallback, and logging for every LLM call.

1. The CSV file is loaded into DuckDB, and information about the dataset is provided to the LLM.
2. The user can ask a question, or the LLM can generate three questions on its own.
3. The LLM generates a SQL query for each question.
4. The query is checked for safety and executed. If it fails, the LLM gets up to three attempts to correct it.
5. The LLM generates a headline and up to three findings based on the results.
6. The system checks whether the numbers in the summary are present in the query results. If validation fails after three attempts, the summary is flagged for review.
7. Every step is recorded in a JSON trace file.

**Tools used:** Python, DuckDB, Pydantic, and Groq API. I used GPT-OSS-20B as the primary model and GPT-OSS-120B as the fallback model, with a temperature of 0.

## 3. Harness Engineering

I implemented the six components of harness engineering that we learned in Week 6:

- **Structure:** Used Pydantic schemas to make sure the LLM follows the expected output format.
- **Retries:** Allowed up to three attempts per call, with increasing wait times.
- **Budget:** Limited each run to 25 LLM calls and 60,000 tokens while tracking cost.
- **Safety:** Restricted execution to a single read-only SELECT query, disabled external file and network access, and set a 10-second timeout and 50-row limit.
- **Fallback:** Switched to the larger model after three consecutive failures.
- **Observability:** Recorded every LLM call, query, result, and validation check in a JSON trace file.

I also used Python to validate numbers instead of relying on another LLM. The validators check for unsupported numbers, empty results, groups with fewer than 10 observations, and sentences longer than 25 words.

## 4. Design Decisions and Trade-Offs

- **SQL instead of Python:** I chose SQL because it was easier to control what the LLM could execute. The limitation is that my current implementation does not support advanced statistical methods like regression or hypothesis testing.
- **Numerical validation:** I used code instead of an LLM to make the validation more consistent. However, this can also reject correctly calculated numbers if they are not directly present in the query results.
- **Safety:** I used both SQL validation and DuckDB's security settings. I considered Docker but wanted to keep the project simple and easy to set up.
- **Summary length:** I limited the summary to three findings to avoid overwhelming the reader with too much information, even though some useful information might be left out.
- **Model selection:** I chose GPT-OSS-20B because it is fast, inexpensive, and I was already familiar with Groq from my previous assignments.

## 5. Evaluation

I evaluated the system using 20 questions across three publicly available datasets: Titanic, Tips, and Penguins. The questions covered descriptive statistics, filtering, counts, group comparisons, missing values, percentages, and correlations.

I calculated the expected answers myself using SQL and compared them with the system's results.

### Results

| Metric | Result |
|---|---:|
| Successful SQL execution | 20/20 (100%) |
| Successful execution on first attempt | 20/20 (100%) |
| Correct analytical answers | 19/20 (95%) |
| Summaries containing the expected answer | 19/20 (95%) |
| Summaries passing numerical validation | 19/20 (95%) |
| Summaries passing both checks | 18/20 (90%) |
| Unsupported numbers caught | 1 |
| Average time per question | 5.8 seconds |
| Total evaluation cost | $0.0052 |
| Fallback model usage | 0 |

The full results are available in `results/eval_results.csv`, and example summaries are available in `results/example_summaries.md`.

### Error Analysis

**Q10 – Incorrect calculation:** The question asked for the average tip percentage. The LLM divided the average tip by the average bill (15.15%) instead of calculating the tip percentage for each observation and then taking the average (16.08%). Since the number came from the query results, the validator did not catch this error.

**Q14 – Unsupported number:** The SQL query for the average party size on Saturdays was correct, but the summary included a number that was not present in the results. Even after three attempts, the LLM did not correct it. The system successfully flagged the summary for review.

## 6. Reflection

One thing that surprised me was how well the LLM performed at generating SQL queries. All 20 queries ran successfully on the first attempt, and I did not have to use the fallback model.

However, I realized that just because a number is correct does not mean it answers the question correctly. As seen in Q10, a number can come from an actual query result and still be the wrong answer to the question.

I also noticed that the LLM sometimes made claims that went beyond what the data showed. For example, in my first evaluation run, one summary suggested that gender influenced tipping behavior based on a small difference in average tips ($3.09 vs. $2.83). Coming from a psychology background, this stood out to me because correlation does not imply causation. My current validator cannot catch these types of errors.

### Limitations

- Small evaluation set of 20 questions using relatively clean datasets.
- The system only works with one table at a time.
- Numerical validation does not verify the context or statistical interpretation.
- Only one model was evaluated, with one run per question.

### Future Improvements

- Validate whether numbers are associated with the correct claims.
- Add a calculator tool for additional calculations.
- Test the system on larger, messier datasets with multiple tables.
- Compare different LLMs and evaluate their consistency across multiple runs.

## 7. Conclusion

Through this project, I was able to apply several concepts we learned throughout the course, including prompting, structured outputs, harness engineering, LLM evaluation, and responsible AI. I used different prompts for question generation, SQL generation, and summarization. I also implemented safety checks and validation to make the system more reliable. This project helped me understand how these concepts work together when building an application using an LLM.

Before taking this course, I thought building an LLM application was mostly about writing a good prompt. While working on this project, I realized how important the systems we build around the LLM are.

Even though the model performed well overall, there were still errors that it could not identify or correct on its own. One thing I learned from this project is that instead of expecting LLMs to always be correct, we should focus on building systems that can catch their mistakes and handle them appropriately.

---

**AI Use Disclosure:** I used AI assistance while developing the code and organizing the documentation. I designed the project, conducted the evaluation, and reviewed the results myself.