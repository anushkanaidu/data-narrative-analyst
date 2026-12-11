"""Data-to-Narrative Analyst: turns a CSV into a short summary with checked numbers.

Steps: profile the data, plan questions, write SQL, run it, check results, summarize, check numbers, save a trace.

Run:  python src/analyst.py data/tips.csv
      python src/analyst.py data/tips.csv "Which day has the highest average tip?"
"""
import json
import math
import sys
import threading
from pathlib import Path
from typing import List

import duckdb
from dotenv import load_dotenv
from pydantic import BaseModel, Field

from harness import BudgetExceeded, Harness, LLMClient, Tracer, check_sql
from validators import readability, sanity_warnings, ungrounded_numbers

TABLE = "data"
MAX_SQL_ATTEMPTS = 3       # tries per question
MAX_SUMMARY_ATTEMPTS = 3   # tries to get a fully checked summary
QUERY_TIMEOUT_S = 10
MAX_RESULT_ROWS = 50


# Shapes the LLM replies must follow

class Plan(BaseModel):
    questions: List[str] = Field(min_length=1, max_length=5)


class SQLAnswer(BaseModel):
    sql: str
    explanation: str


class Finding(BaseModel):
    finding: str = Field(description="One plain-English sentence")
    number: str = Field(description="The key number, copied from the results")
    so_what: str = Field(description="Why a decision-maker should care, one sentence")


class Summary(BaseModel):
    headline: str
    findings: List[Finding] = Field(min_length=1, max_length=3)
    caveats: List[str] = Field(default_factory=list, max_length=3)

    def as_text(self):
        parts = [self.headline]
        for f in self.findings:
            parts += [f.finding, f.number, f.so_what]
        parts += self.caveats
        return " ".join(parts)


# Prompts

SYSTEM = "You are a careful data analyst. You always reply with a single JSON object and nothing else."

PLAN_PROMPT = """Here is a profile of a dataset loaded as the DuckDB table `{table}`:

{profile}

Pick 3 questions a manager would want answered from this data. Each question must be
answerable with ONE SQL query on this table. Prefer comparisons between groups and
rates over raw lists.

Return JSON: {{"questions": ["...", "...", "..."]}}"""

SQL_PROMPT = """Dataset profile (DuckDB table `{table}`):

{profile}

Question: {question}

Write ONE DuckDB SELECT query that answers the question.
Rules:
- Use only the table `{table}` and the columns listed above.
- Read-only: a single SELECT (CTEs allowed). No other statements.
- Give every computed column a clear alias.
- When you compute an average or rate per group, also return the group size as `n`.
- Return at most {max_rows} rows.
{feedback}
Return JSON: {{"sql": "...", "explanation": "one sentence on what the query does"}}"""

SUMMARY_PROMPT = """You are writing an executive summary for a busy manager.

Question(s) and query results (JSON):
{results}

Data warnings found by automatic checks: {warnings}

Rules:
- Use ONLY numbers that appear in the results above. Round sensibly, but do not invent,
  add, subtract, or estimate new numbers.
- At most 3 findings. Each finding is one short sentence, a key number, and a "so what".
- Keep every sentence under 25 words. Use plain language, no jargon.
- If a warning says a sample is small, add a caveat about it.
{feedback}
Return JSON: {{"headline": "...", "findings": [{{"finding": "...", "number": "...", "so_what": "..."}}], "caveats": ["..."]}}"""


# Sandbox

def load_dataset(csv_path):
    """Load the CSV into DuckDB, then turn off file and network access."""
    con = duckdb.connect(":memory:")
    con.execute(f"CREATE TABLE {TABLE} AS SELECT * FROM read_csv_auto(?)", [str(csv_path)])
    con.execute("SET enable_external_access = false")
    con.execute("SET lock_configuration = true")
    return con


def columns(con):
    """Column names of the table."""
    return [r[0] for r in con.execute(f"DESCRIBE {TABLE}").fetchall()]


def run_sql(con, sql, timeout=QUERY_TIMEOUT_S, max_rows=MAX_RESULT_ROWS):
    """Run a query with a time limit and a row limit."""
    timer = threading.Timer(timeout, con.interrupt)
    timer.start()
    try:
        cur = con.execute(f"SELECT * FROM ({sql.strip().rstrip(';')}) AS q LIMIT {max_rows}")
        names = [d[0] for d in cur.description]
        return [{n: _clean(v) for n, v in zip(names, row)} for row in cur.fetchall()]
    finally:
        timer.cancel()


def _clean(v):
    """Turn DuckDB values into plain Python values."""
    if isinstance(v, float) and math.isnan(v):
        return None
    if isinstance(v, (int, float, str, bool)) or v is None:
        return v
    try:
        return float(v)
    except (TypeError, ValueError):
        return str(v)


# Profile

def profile_dataset(con):
    """Describe each column for the prompts, without the LLM."""
    n_rows = con.execute(f"SELECT COUNT(*) FROM {TABLE}").fetchone()[0]
    lines = [f"Rows: {n_rows}", "Columns:"]
    for name, dtype, *_ in con.execute(f"DESCRIBE {TABLE}").fetchall():
        col = f'"{name}"'
        nulls = con.execute(f"SELECT COUNT(*) - COUNT({col}) FROM {TABLE}").fetchone()[0]
        if dtype.upper() in {"TINYINT", "SMALLINT", "INTEGER", "BIGINT", "DOUBLE", "FLOAT", "DECIMAL"} \
                or dtype.upper().startswith("DECIMAL"):
            lo, hi, avg = con.execute(f"SELECT MIN({col}), MAX({col}), AVG({col}) FROM {TABLE}").fetchone()
            detail = f"min={lo}, max={hi}, mean={round(avg, 2) if avg is not None else None}"
        else:
            top = con.execute(
                f"SELECT {col}, COUNT(*) AS c FROM {TABLE} GROUP BY 1 ORDER BY c DESC LIMIT 5"
            ).fetchall()
            detail = "top values: " + ", ".join(f"{v} ({c})" for v, c in top)
        lines.append(f"- {name} ({dtype}, {nulls} nulls): {detail}")
    return "\n".join(lines)


# Steps

def answer_question(con, harness, tracer, profile, question):
    """Write and run SQL for one question, sending any error back to the LLM to fix."""
    cols = columns(con)
    feedback = ""
    for attempt in range(1, MAX_SQL_ATTEMPTS + 1):
        prompt = SQL_PROMPT.format(table=TABLE, profile=profile, question=question,
                                   max_rows=MAX_RESULT_ROWS, feedback=feedback)
        answer = harness.call_json("write_sql", SYSTEM, prompt, SQLAnswer)

        ok, reason = check_sql(answer.sql, [TABLE], cols)
        if not ok:
            tracer.log("safety_block", question=question, attempt=attempt, sql=answer.sql, reason=reason)
            feedback = f"\nYour last query was blocked by the safety check: {reason}. Fix it.\n"
            continue

        try:
            rows = run_sql(con, answer.sql)
        except Exception as e:
            error = str(e).splitlines()[0][:300]
            tracer.log("execute", question=question, attempt=attempt, sql=answer.sql, ok=False, error=error)
            feedback = f"\nYour last query failed with this DuckDB error: {error}\nFix the query.\n"
            continue

        warnings = sanity_warnings(rows)
        tracer.log("execute", question=question, attempt=attempt, sql=answer.sql, ok=True,
                   rows=rows, warnings=warnings)
        if "empty result" in warnings or "all values are NULL" in warnings:
            feedback = f"\nYour last query returned no usable data ({warnings[0]}). Check your filters.\n"
            continue
        return {"question": question, "sql": answer.sql, "rows": rows, "warnings": warnings,
                "attempts": attempt, "ok": True}

    return {"question": question, "sql": None, "rows": [], "warnings": [], "attempts": MAX_SQL_ATTEMPTS,
            "ok": False}


def summarize(harness, tracer, answers):
    """Write the summary and rewrite it until every number matches a result."""
    good = [a for a in answers if a["ok"]]
    results = [a["rows"] for a in good]
    payload = json.dumps([{"question": a["question"], "rows": a["rows"]} for a in good], indent=1)
    warnings = sorted({w for a in good for w in a["warnings"]}) or "none"
    questions_text = " ".join(a["question"] for a in answers)

    feedback, first_draft_ungrounded = "", None
    for attempt in range(1, MAX_SUMMARY_ATTEMPTS + 1):
        prompt = SUMMARY_PROMPT.format(results=payload, warnings=warnings, feedback=feedback)
        summary = harness.call_json("summarize", SYSTEM, prompt, Summary)
        bad = ungrounded_numbers(summary.as_text(), results, questions_text)
        if first_draft_ungrounded is None:
            first_draft_ungrounded = len(bad)
        read = readability(summary.as_text())
        tracer.log("grounding_check", attempt=attempt, ungrounded=bad, readability=read)
        # Numbers must match; long sentences are allowed on the last try.
        if not bad and (not read["long_sentences"] or attempt == MAX_SUMMARY_ATTEMPTS):
            return summary, {"grounded": True, "first_draft_ungrounded": first_draft_ungrounded,
                             "final_ungrounded": 0, "summary_attempts": attempt, "readability": read}
        feedback = ""
        if bad:
            feedback += (f"\nYour last summary used numbers that are NOT in the results: {bad}. "
                         f"Rewrite it using only numbers from the results.\n")
        if read["long_sentences"]:
            feedback += f"\nThese sentences are too long, shorten them: {read['long_sentences']}\n"

    # Still not checked after all tries, so flag it for a person to review.
    summary.caveats = (summary.caveats + [f"Needs human review: these numbers could not be verified: {bad}"])[-3:]
    return summary, {"grounded": False, "first_draft_ungrounded": first_draft_ungrounded,
                     "final_ungrounded": len(bad), "summary_attempts": MAX_SUMMARY_ATTEMPTS,
                     "readability": read}


# Run

def analyze(csv_path, question=None, llm=None, save_trace=True):
    """Run everything; with no question, the analyst picks its own."""
    tracer = Tracer(csv_path, mode="question" if question else "autonomous")
    harness = Harness(llm or LLMClient(), tracer)
    con = load_dataset(csv_path)
    profile = profile_dataset(con)
    tracer.log("profile", profile=profile)

    report = {"dataset": str(csv_path), "answers": [], "summary": None, "checks": {}}
    try:
        if question:
            questions = [question]
        else:
            questions = harness.call_json("plan", SYSTEM, PLAN_PROMPT.format(table=TABLE, profile=profile),
                                          Plan).questions[:3]
        report["answers"] = [answer_question(con, harness, tracer, profile, q) for q in questions]
        if any(a["ok"] for a in report["answers"]):
            summary, checks = summarize(harness, tracer, report["answers"])
            report["summary"], report["checks"] = summary.model_dump(), checks
        else:
            report["error"] = "No question could be answered with a valid query."
    except BudgetExceeded as e:
        report["error"] = f"Stopped by budget control: {e}"
    except RuntimeError as e:
        report["error"] = str(e)

    report["usage"] = harness.budget.summary()
    report["circuit_open"] = harness.breaker.open
    tracer.log("done", usage=report["usage"], error=report.get("error"))
    report["run_id"] = tracer.run_id
    if save_trace:
        tracer.data["report"] = report
        report["trace"] = str(tracer.save())
    return report


def to_markdown(report):
    """Format the report as a short summary."""
    lines = [f"# Executive summary - {Path(report['dataset']).name}", ""]
    s = report.get("summary")
    if not s:
        return "\n".join(lines + [f"Analysis failed: {report.get('error')}"])
    lines += [f"**{s['headline']}**", ""]
    for i, f in enumerate(s["findings"], 1):
        lines.append(f"{i}. {f['finding']} (**{f['number']}**) - {f['so_what']}")
    if s["caveats"]:
        lines += ["", "**Caveats**"] + [f"- {c}" for c in s["caveats"]]
    lines += ["", "**How I got these numbers**"]
    for a in report["answers"]:
        status = f"`{a['sql']}`" if a["ok"] else "could not be answered"
        lines.append(f"- {a['question']} -> {status}")
    c, u = report["checks"], report["usage"]
    lines += ["", f"_Grounded: {c.get('grounded')} | LLM calls: {u['llm_calls']} | "
                  f"est. cost: ${u['est_cost_usd']:.4f} | trace: {report.get('trace')}_"]
    return "\n".join(lines)


if __name__ == "__main__":
    load_dotenv()
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    result = analyze(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
    print(to_markdown(result))
