"""Run the 20 test questions, then an autonomous run on each dataset (needs GROQ_API_KEY).

Run:  python src/evaluate.py
"""
import time
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

from analyst import analyze, to_markdown
from validators import extract_numbers, numbers_in_results

ROOT = Path(__file__).parent.parent
RESULTS = ROOT / "results"
DATA = ROOT / "data"
PAUSE_S = 2  # pause between questions to stay under Groq rate limits


def value_matches(expected, values, rel_tol=0.005, abs_tol=0.01):
    """True if the expected value is in the results (as a number or percentage)."""
    for v in values:
        for candidate in (v, v * 100, v / 100):
            if abs(candidate - expected) <= max(abs_tol, rel_tol * abs(expected)):
                return True
    return False


def label_matches(labels, rows):
    """True if the expected group name is in the results."""
    if not labels:
        return True
    cells = {str(v).strip().lower() for row in rows for v in row.values()}
    return any(lab.lower() in cells for lab in labels.split("|"))


def summary_states(expected, summary):
    """True if the summary states the expected value, allowing for rounding."""
    if not summary:
        return False
    text = " ".join([summary["headline"]] + [" ".join(f.values()) for f in summary["findings"]])
    for _, value, decimals in extract_numbers(text):
        tol = max(0.5 * 10 ** (-decimals), 0.005 * abs(expected))
        if any(abs(c - value) <= tol + 1e-9 for c in (expected, expected * 100)):
            return True
    return False


def run_questions():
    """Ask each test question and record the results."""
    questions = pd.read_csv(ROOT / "tests" / "questions.csv", keep_default_na=False)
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
    """Average the results overall and by question type."""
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
    """Let the analyst pick its own questions on each dataset."""
    parts = []
    for csv in sorted(DATA.glob("*.csv")):
        print(f"Autonomous run on {csv.name} ...")
        parts.append(to_markdown(analyze(csv)))
        time.sleep(PAUSE_S)
    (RESULTS / "example_summaries.md").write_text("\n\n---\n\n".join(parts))


if __name__ == "__main__":
    load_dotenv()
    RESULTS.mkdir(exist_ok=True)
    results = run_questions()
    results.to_csv(RESULTS / "eval_results.csv", index=False)
    summary = summarize_results(results)
    summary.to_csv(RESULTS / "eval_summary.csv", index=False)
    print("\n" + summary.to_string(index=False))
    run_demo()
    print(f"\nSaved results to {RESULTS}/")
