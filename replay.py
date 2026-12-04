"""Replay a saved trace: re-run every SQL query and check that the results are identical.

This is what "show your work" means in this project. Anyone can take a trace file
and confirm that the numbers in the summary really came from these queries.
No API key is needed, because replay never calls the LLM.

Run:  python replay.py traces/<run_id>.json
"""
import json
import sys

from analyst import load_dataset, run_sql
from validators import ungrounded_numbers


def replay(trace_path):
    trace = json.loads(open(trace_path).read())
    report = trace.get("report", {})
    con = load_dataset(trace["dataset"])

    checks = []
    for answer in report.get("answers", []):
        if not answer["ok"]:
            continue
        rows = run_sql(con, answer["sql"])
        checks.append({"question": answer["question"], "matches": rows == answer["rows"]})

    summary = report.get("summary")
    regrounded = None
    if summary:
        text = " ".join([summary["headline"], *(" ".join(f.values()) for f in summary["findings"])])
        results = [run_sql(con, a["sql"]) for a in report["answers"] if a["ok"]]
        questions = " ".join(a["question"] for a in report["answers"])
        regrounded = ungrounded_numbers(text, results, questions)
    return checks, regrounded


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    checks, ungrounded = replay(sys.argv[1])
    for c in checks:
        print(f"[{'MATCH' if c['matches'] else 'DIFFERENT'}] {c['question']}")
    print(f"\nQueries reproduced: {sum(c['matches'] for c in checks)}/{len(checks)}")
    if ungrounded is not None:
        print("Summary numbers grounded in re-run results:", "yes" if not ungrounded else f"no -> {ungrounded}")
