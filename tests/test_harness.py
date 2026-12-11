"""Offline tests with a fake LLM, so no API key is needed.

Run:  pytest -q
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "src"))

from analyst import analyze, load_dataset, run_sql
from harness import Budget, BudgetExceeded, CircuitBreaker, FALLBACK_MODEL, check_sql
from validators import readability, sanity_warnings, ungrounded_numbers

TIPS = ROOT / "data" / "tips.csv"
GOOD_SQL = "SELECT day, ROUND(AVG(tip), 2) AS avg_tip, COUNT(*) AS n FROM data GROUP BY day ORDER BY avg_tip DESC"


class FakeLLM:
    """Gives fixed replies so the pipeline can run without Groq."""

    def __init__(self, sql_replies, summary_replies):
        self.sql_replies, self.summary_replies = list(sql_replies), list(summary_replies)
        self.models = []

    def complete(self, model, system, user):
        self.models.append(model)
        if "Write ONE DuckDB" in user:
            reply = self.sql_replies.pop(0)
        else:
            reply = self.summary_replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply if isinstance(reply, str) else json.dumps(reply), 100, 50


def sql(q):
    return {"sql": q, "explanation": "test"}


def summary(number):
    return {"headline": "Sunday has the highest tips",
            "findings": [{"finding": "Sunday has the highest average tip.", "number": number,
                          "so_what": "Schedule experienced staff on Sundays."}],
            "caveats": []}


# Safety

@pytest.mark.parametrize("query", [
    "DROP TABLE data",
    "SELECT * FROM data; DELETE FROM data",
    "SELECT * FROM read_csv_auto('/etc/passwd')",
    "SELECT * FROM other_table",
    "INSTALL httpfs",
])
def test_unsafe_sql_is_blocked(query):
    ok, _ = check_sql(query, ["data"], ["tip", "day"])
    assert not ok


def test_safe_sql_is_allowed():
    assert check_sql(GOOD_SQL, ["data"])[0]
    assert check_sql("WITH t AS (SELECT * FROM data) SELECT COUNT(*) FROM t", ["data"])[0]


def test_sandbox_blocks_file_access_even_if_guard_is_skipped():
    con = load_dataset(TIPS)
    with pytest.raises(Exception):
        run_sql(con, "SELECT * FROM read_csv_auto('data/titanic.csv')")


# Guardrails

def test_grounding_catches_made_up_numbers():
    results = [[{"day": "Sun", "avg_tip": 3.26, "n": 76}]]
    assert ungrounded_numbers("Sunday tips average $3.26 across 76 bills.", results) == []
    assert ungrounded_numbers("Sunday tips average $4.10.", results) == ["$4.10"]


def test_grounding_does_not_turn_dollars_into_percentages():
    results = [[{"avg_tip": 3.0}]]
    assert ungrounded_numbers("The average tip is $300.", results) == ["$300"]


def test_grounding_accepts_rounding_and_percentages():
    results = [[{"survival_rate": 0.3838}]]
    assert ungrounded_numbers("About 38% survived (38.4%).", results) == []


def test_sanity_warnings():
    assert sanity_warnings([]) == ["empty result"]
    assert any("small sample" in w for w in sanity_warnings([{"group": "a", "n": 4}]))


def test_readability_flags_long_sentences():
    long = " ".join(["word"] * 30) + "."
    assert readability(long)["long_sentences"]


# Harness

def test_budget_stops_runaway_calls():
    b = Budget(max_calls=1)
    b.add("openai/gpt-oss-20b", 10, 10)
    with pytest.raises(BudgetExceeded):
        b.check()


def test_circuit_breaker_switches_to_fallback():
    cb = CircuitBreaker(threshold=2)
    cb.record(False)
    cb.record(False)
    assert cb.open and cb.model() == FALLBACK_MODEL


# End to end

def test_pipeline_recovers_from_bad_sql_and_hallucinated_number(tmp_path, monkeypatch):
    monkeypatch.setattr("harness.TRACES_DIR", tmp_path)
    monkeypatch.setattr("harness.time.sleep", lambda s: None)
    llm = FakeLLM(
        sql_replies=[sql("DROP TABLE data"), sql("SELECT dayz FROM data"), sql(GOOD_SQL)],
        summary_replies=[summary("$4.10"), summary("$3.26")],
    )
    report = analyze(TIPS, "Which day has the highest average tip?", llm=llm, save_trace=False)
    answer = report["answers"][0]
    assert answer["ok"] and answer["attempts"] == 3
    assert report["checks"]["first_draft_ungrounded"] == 1
    assert report["checks"]["final_ungrounded"] == 0


def test_invalid_json_is_retried(monkeypatch):
    monkeypatch.setattr("harness.time.sleep", lambda s: None)
    llm = FakeLLM(sql_replies=["not json", sql(GOOD_SQL)], summary_replies=[summary("$3.26")])
    report = analyze(TIPS, "Which day has the highest average tip?", llm=llm, save_trace=False)
    assert report["answers"][0]["ok"]


def test_unverifiable_summary_is_flagged_for_human_review(monkeypatch):
    monkeypatch.setattr("harness.time.sleep", lambda s: None)
    llm = FakeLLM(sql_replies=[sql(GOOD_SQL)], summary_replies=[summary("$9.99")] * 3)
    report = analyze(TIPS, "Which day has the highest average tip?", llm=llm, save_trace=False)
    assert report["checks"]["grounded"] is False
    assert "Needs human review" in report["summary"]["caveats"][-1]


def test_fallback_model_gets_used_after_three_failures(monkeypatch):
    monkeypatch.setattr("harness.time.sleep", lambda s: None)
    fail = RuntimeError("API down")
    llm = FakeLLM(sql_replies=[fail, fail, fail, sql(GOOD_SQL)], summary_replies=[summary("$3.26")])
    report = analyze(TIPS, "Which day has the highest average tip?", llm=llm, save_trace=False)
    assert report["answers"][0]["ok"]
    assert llm.models[3] == FALLBACK_MODEL and report["circuit_open"]


def test_failed_calls_count_toward_budget():
    b = Budget(max_calls=2)
    b.add("openai/gpt-oss-20b", 0, 0)
    b.add("openai/gpt-oss-20b", 0, 0)
    with pytest.raises(BudgetExceeded):
        b.check()
