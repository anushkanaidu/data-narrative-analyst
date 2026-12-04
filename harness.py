"""The harness: the control layer between the analyst and the LLM.

I organized this file around the six harness components from Week 6
(Layer 3 - Harness Engineering):

    Structure      -> call_json() validates every LLM reply against a Pydantic schema
    Retries        -> exponential backoff + jitter on API errors and bad JSON
    Budget         -> caps on LLM calls and tokens per run
    Safety         -> check_sql() only lets read-only SELECT queries through
    Fallback       -> a circuit breaker switches to a backup model after repeated failures
    Observability  -> Tracer logs every step to a JSON trace that can be replayed

The flow follows the lecture's conceptual harness:
safety -> retry -> structure -> evaluate -> log.
"""
import json
import os
import random
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, ValidationError

PRIMARY_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
FALLBACK_MODEL = os.getenv("GROQ_FALLBACK_MODEL", "openai/gpt-oss-120b")

# Groq on-demand prices in USD per 1M tokens (input, output), checked Dec 2026.
# Used only to estimate cost in the trace. Update if Groq changes its pricing.
PRICE_PER_M = {
    "openai/gpt-oss-20b": (0.075, 0.30),
    "openai/gpt-oss-120b": (0.15, 0.60),
}

MAX_RETRIES = 3            # attempts per LLM call
BASE_DELAY = 1.0           # seconds, doubled each retry
MAX_LLM_CALLS = 25         # budget per run
MAX_TOKENS_PER_RUN = 60_000
FAILURES_TO_OPEN = 3       # circuit breaker threshold

TRACES_DIR = Path(__file__).parent / "traces"


# ---------------------------------------------------------------- Observability

class Tracer:
    """Records every step of a run so it can be inspected or replayed later."""

    def __init__(self, dataset, mode):
        self.run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        self.data = {"run_id": self.run_id, "dataset": str(dataset), "mode": mode, "steps": []}
        self.t0 = time.perf_counter()

    def log(self, step, **details):
        details = {k: _jsonable(v) for k, v in details.items()}
        self.data["steps"].append({"step": step, "t": round(time.perf_counter() - self.t0, 3), **details})

    def save(self, folder=None):
        folder = Path(folder or TRACES_DIR)
        folder.mkdir(exist_ok=True)
        path = folder / f"{self.run_id}.json"
        path.write_text(json.dumps(self.data, indent=2))
        return path


def _jsonable(v):
    try:
        json.dumps(v)
        return v
    except TypeError:
        return str(v)


# ---------------------------------------------------------------------- Budget

class BudgetExceeded(Exception):
    pass


class Budget:
    def __init__(self, max_calls=MAX_LLM_CALLS, max_tokens=MAX_TOKENS_PER_RUN):
        self.max_calls, self.max_tokens = max_calls, max_tokens
        self.calls = self.prompt_tokens = self.completion_tokens = 0
        self.cost = 0.0

    def check(self):
        if self.calls >= self.max_calls:
            raise BudgetExceeded(f"LLM call budget reached ({self.max_calls} calls)")
        if self.prompt_tokens + self.completion_tokens >= self.max_tokens:
            raise BudgetExceeded(f"token budget reached ({self.max_tokens} tokens)")

    def add(self, model, prompt_tokens, completion_tokens):
        self.calls += 1
        self.prompt_tokens += prompt_tokens
        self.completion_tokens += completion_tokens
        price_in, price_out = PRICE_PER_M.get(model, (0.0, 0.0))
        self.cost += (prompt_tokens * price_in + completion_tokens * price_out) / 1_000_000

    def summary(self):
        return {"llm_calls": self.calls, "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens, "est_cost_usd": round(self.cost, 6)}


# -------------------------------------------------------------------- Fallback

class CircuitBreaker:
    """After FAILURES_TO_OPEN failed calls in a row, stop using the primary model."""

    def __init__(self, threshold=FAILURES_TO_OPEN):
        self.threshold, self.failures, self.open = threshold, 0, False

    def record(self, success):
        self.failures = 0 if success else self.failures + 1
        if self.failures >= self.threshold:
            self.open = True

    def model(self):
        return FALLBACK_MODEL if self.open else PRIMARY_MODEL


# ---------------------------------------------------------------------- Safety

FORBIDDEN_SQL = re.compile(
    r"\b(insert|update|delete|drop|create|alter|attach|detach|copy|export|import|install|load|"
    r"pragma|set|call|read_csv|read_csv_auto|read_parquet|read_json|glob|httpfs)\b",
    re.IGNORECASE,
)


def check_sql(sql, allowed_tables, columns=()):
    """Return (ok, reason). Only one read-only SELECT on the loaded table is allowed."""
    cleaned = sql.strip().rstrip(";").strip()
    if ";" in cleaned:
        return False, "only one statement is allowed"
    if not re.match(r"^(select|with)\b", cleaned, re.IGNORECASE):
        return False, "query must start with SELECT or WITH"
    bad = FORBIDDEN_SQL.search(cleaned)
    if bad:
        return False, f"keyword not allowed: {bad.group(0)}"
    # Any table after FROM/JOIN must be the dataset table or a CTE defined in the query.
    # (Column names are also allowed so that EXTRACT(year FROM some_column) still works.)
    ctes = {m.lower() for m in re.findall(r"(\w+)\s+as\s*\(", cleaned, re.IGNORECASE)}
    allowed = {t.lower() for t in allowed_tables} | ctes | {c.lower() for c in columns}
    for name in re.findall(r"\b(?:from|join)\s+([\w\"']+)", cleaned, re.IGNORECASE):
        name = name.strip("\"'").lower()
        if name not in allowed:
            return False, f"unknown table: {name}"
    return True, "ok"


# ----------------------------------------------------------- Structure + Retries

class LLMClient:
    """Thin wrapper around Groq so tests can swap in a fake client."""

    def __init__(self):
        from groq import Groq

        key = os.getenv("GROQ_API_KEY")
        if not key:
            raise RuntimeError("GROQ_API_KEY is not set. Add it to a .env file or your environment.")
        self.client = Groq(api_key=key)

    def complete(self, model, system, user):
        resp = self.client.chat.completions.create(
            model=model,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        )
        usage = resp.usage
        return resp.choices[0].message.content, usage.prompt_tokens, usage.completion_tokens


class Harness:
    def __init__(self, llm, tracer, budget=None, breaker=None, sleep=time.sleep):
        self.llm, self.tracer = llm, tracer
        self.budget = budget or Budget()
        self.breaker = breaker or CircuitBreaker()
        self.sleep = sleep

    def call_json(self, step, system, user, schema: type[BaseModel]):
        """Call the LLM and return a validated `schema` object.

        Retries with exponential backoff + jitter when the API fails or the reply
        does not match the schema. The validation error is sent back to the model
        on the next attempt so it can fix its own output.
        """
        last_error = None
        for attempt in range(1, MAX_RETRIES + 1):
            self.budget.check()
            model = self.breaker.model()
            prompt = user if last_error is None else (
                f"{user}\n\nYour previous reply was invalid: {last_error}\n"
                f"Return only valid JSON that matches the schema."
            )
            start = time.perf_counter()
            try:
                text, p_tok, c_tok = self.llm.complete(model, system, prompt)
                self.budget.add(model, p_tok, c_tok)
                result = schema.model_validate_json(_strip_fences(text))
                self.breaker.record(True)
                self.tracer.log(step, attempt=attempt, model=model, ok=True,
                                latency_s=round(time.perf_counter() - start, 3),
                                tokens=p_tok + c_tok, output=result.model_dump())
                return result
            except BudgetExceeded:
                raise
            except (ValidationError, ValueError) as e:
                last_error = str(e).splitlines()[0][:300]
            except Exception as e:  # API errors, timeouts, rate limits
                last_error = f"{type(e).__name__}: {e}"[:300]
            self.breaker.record(False)
            self.tracer.log(step, attempt=attempt, model=model, ok=False, error=last_error)
            if attempt < MAX_RETRIES:
                self.sleep(BASE_DELAY * 2 ** (attempt - 1) + random.uniform(0, 0.5))
        raise RuntimeError(f"{step} failed after {MAX_RETRIES} attempts: {last_error}")


def _strip_fences(text):
    """Some models wrap JSON in ```json fences even in JSON mode."""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    return text
