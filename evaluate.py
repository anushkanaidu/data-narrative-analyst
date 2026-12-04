"""Evaluate the Data-to-Narrative Analyst.

Part 1 - Question accuracy (needs GROQ_API_KEY):
    Runs all 20 questions in tests/questions.csv. The expected answers were computed
    with the reference SQL in the same file, so they are exact. For each question I record:
      - exec_ok          : did the analyst produce a query that ran?
      - answer_correct   : does the query result contain the expected value (and label)?
      - summary_correct  : does the final summary state the expected value?
      - first_draft_ungrounded / final_ungrounded : unsupported numbers before vs. after
        the grounding guardrail (the first draft is what you would get with no guardrail)
      - sql_attempts, llm_calls, latency, tokens, estimated cost

Part 2 - Autonomous demo (needs GROQ_API_KEY):
    Runs the analyst with no question on each dataset and saves the executive summaries.

Run:  python evaluate.py            (both parts)
      python evaluate.py --no-demo  (part 1 only)
      python evaluate.py --limit 5  (first 5 questions, for a quick check)
"""
import argparse
import time
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

from analyst import analyze, to_markdown
from validators import extract_numbers, numbers_in_results

ROOT = Path(__file__).parent
RESULTS = ROOT / "results"
DATA = ROOT / "data"
PAUSE_S = 2  # stay under Groq's free-tier rate limits


def value_matches(expected, values, rel_tol=0.005, abs_tol=0.01):
    """Expected value found among `values` (also accepts proportion <-> percentage)."""
    for v in values:
        for candidate in (v, v * 100, v / 100):
            if abs(candidate - expected) <= max(abs_tol, rel_tol * abs(expected)):
                return True
    return False


def label_matches(labels, rows):
    if not labels:
        return True
    cells = {str(v).strip().lower() for row in rows for v in row.values()}
    return any(lab.lower() in cells for lab in labels.split("|"))


def summary_states(expected, summary):
    """The summary mentions the expected value, allowing for normal rounding."""
    if not summary:
        return False
    text = " ".join([summary["headline"]] + [" ".join(f.values()) for f in summary["findings"]])
    for _, value, decimals in extract_numbers(text):
        tol = max(0.5 * 10 ** (-decimals), 0.005 * abs(expected))
        if any(abs(c - value) <= tol + 1e-9 for c in (expected, expected * 100)):
            return True
    return False


def run_questions(limit=None):
    questions = pd.read_csv(ROOT / "tests" / "questions.csv", keep_default_na=False)
    if limit:
        questions = questions.head(limit)
    rows = []
    for _, q in questions.iterrows():
        start = time.perf_counter()
        report = analyze(DATA / f"{q['dataset']}.csv", q["question"])
        latency = time.perf_counter() - start
        answer = report["answers"][0] if report["answers"] else {"ok": False, "rows": [], "attempts": 0, "sql": None}
        expected = float(q["expected_value"])
        checks, usage = report.get("checks", {}), report["usage"]
        row = {
            "id": q["id"], "dataset": q["dataset"], "type": q["type"], "question": q["question"],
            "expected": expected, "sql": answer["sql"],
            "exec_ok": int(answer["ok"]),
            "answer_correct": int(answer["ok"] and value_matches(expected, numbers_in_results([answer["rows"]]))
                                  and label_matches(q["expected_label"], answer["rows"])),
            "summary_correct": int(summary_states(expected, report.get("summary"))),
            "sql_attempts": answer["attempts"],
            "first_draft_ungrounded": checks.get("first_draft_ungrounded"),
            "final_ungrounded": checks.get("final_ungrounded"),
            "summary_attempts": checks.get("summary_attempts"),
            "llm_calls": usage["llm_calls"],
            "tokens": usage["prompt_tokens"] + usage["completion_tokens"],
            "est_cost_usd": usage["est_cost_usd"],
            "latency_s": round(latency, 2),
            "error": report.get("error", ""),
            "trace": report.get("trace", ""),
        }
        rows.append(row)
        print(f"Q{q['id']:>2} exec={row['exec_ok']} correct={row['answer_correct']} "
              f"summary={row['summary_correct']} ungrounded {row['first_draft_ungrounded']}->{row['final_ungrounded']} "
              f"({row['latency_s']}s)")
        time.sleep(PAUSE_S)
    return pd.DataFrame(rows)


def summarize_results(df):
    def block(d, name):
        return {
            "group": name, "n": len(d),
            "exec_success_rate": round(d["exec_ok"].mean(), 3),
            "answer_accuracy": round(d["answer_correct"].mean(), 3),
            "summary_accuracy": round(d["summary_correct"].mean(), 3),
            "avg_sql_attempts": round(d["sql_attempts"].mean(), 2),
            "ungrounded_first_draft_total": int(d["first_draft_ungrounded"].fillna(0).sum()),
            "ungrounded_final_total": int(d["final_ungrounded"].fillna(0).sum()),
            "avg_latency_s": round(d["latency_s"].mean(), 2),
            "avg_tokens": round(d["tokens"].mean()),
            "total_cost_usd": round(d["est_cost_usd"].sum(), 4),
        }
    out = [block(df, "overall")] + [block(g, f"type={t}") for t, g in df.groupby("type")]
    return pd.DataFrame(out)


def run_demo():
    parts = []
    for csv in sorted(DATA.glob("*.csv")):
        print(f"Autonomous run on {csv.name} ...")
        parts.append(to_markdown(analyze(csv)))
        time.sleep(PAUSE_S)
    (RESULTS / "example_summaries.md").write_text("\n\n---\n\n".join(parts))


if __name__ == "__main__":
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int)
    parser.add_argument("--no-demo", action="store_true")
    args = parser.parse_args()

    RESULTS.mkdir(exist_ok=True)
    results = run_questions(args.limit)
    results.to_csv(RESULTS / "eval_results.csv", index=False)
    summary = summarize_results(results)
    summary.to_csv(RESULTS / "eval_summary.csv", index=False)
    print("\n" + summary.to_string(index=False))
    if not args.no_demo:
        run_demo()
    print(f"\nSaved results to {RESULTS}/")
