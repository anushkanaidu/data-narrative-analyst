"""Checks written in plain code, with no LLM: number grounding, result sanity, and readability."""
import math
import re

MIN_GROUP_SIZE = 10        # smaller groups get a small-sample warning
MAX_SENTENCE_WORDS = 25    # longest sentence allowed, to keep it easy to read

NUMBER_RE = re.compile(r"(?<![\w.])-?\$?\d[\d,]*(?:\.\d+)?%?")


# 1. Grounding

def extract_numbers(text):
    found = []
    for m in NUMBER_RE.finditer(text or ""):
        raw = m.group(0)
        clean = raw.replace("$", "").replace(",", "").rstrip("%")
        try:
            value = float(clean)
        except ValueError:
            continue
        decimals = len(clean.split(".")[1]) if "." in clean else 0
        found.append((raw, value, decimals))
    return found


def numbers_in_results(results):
    values = set()
    for rows in results:
        for row in rows:
            for v in row.values():
                if isinstance(v, bool):
                    values.add(float(v))
                elif isinstance(v, (int, float)) and not (isinstance(v, float) and math.isnan(v)):
                    values.add(float(v))
    return values


def is_supported(value, decimals, allowed):
    """True if the number matches a result after rounding (38.4% also matches 0.384)."""
    tolerance = 0.5 * 10 ** (-decimals) + 1e-9
    for a in allowed:
        candidates = [a]
        if abs(a) <= 1:  # only proportions can be written as percentages
            candidates.append(a * 100)
        for candidate in candidates:
            if abs(candidate - value) <= tolerance:
                return True
    return False


def ungrounded_numbers(summary_text, results, extra_allowed_text=""):
    """Return numbers in the summary that are not in the results or the question."""
    allowed = numbers_in_results(results)
    allowed |= {v for _, v, _ in extract_numbers(extra_allowed_text)}
    return [raw for raw, value, dec in extract_numbers(summary_text)
            if not is_supported(value, dec, allowed)]


# 2. Sanity checks

def sanity_warnings(rows):
    """Warn about empty results, all-NULL results, and small groups."""
    if not rows:
        return ["empty result"]
    warnings = []
    if all(v is None for row in rows for v in row.values()):
        warnings.append("all values are NULL")
    count_cols = [c for c in rows[0] if re.search(r"(^n$|^n_|count|num_|_n$|size)", c, re.IGNORECASE)]
    for col in count_cols:
        small = [r[col] for r in rows if isinstance(r[col], (int, float)) and 0 < r[col] < MIN_GROUP_SIZE]
        if small:
            warnings.append(f"small sample: some groups in '{col}' have fewer than {MIN_GROUP_SIZE} rows")
    return warnings


# 3. Readability

def sentences(text):
    return [s for s in re.split(r"(?<=[.!?])\s+", (text or "").strip()) if s]


def readability(text):
    """Count words per sentence and list sentences that are too long."""
    sents = sentences(text)
    if not sents:
        return {"avg_words": 0, "max_words": 0, "long_sentences": []}
    lengths = [len(s.split()) for s in sents]
    return {
        "avg_words": round(sum(lengths) / len(lengths), 1),
        "max_words": max(lengths),
        "long_sentences": [s for s, n in zip(sents, lengths) if n > MAX_SENTENCE_WORDS],
    }
