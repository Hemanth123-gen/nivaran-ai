"""Text embeddings (384 dimensions, matching the database columns).

Offline default: hashed character n-grams + words. Deterministic, needs no download, handles Devanagari and is fast
(< 1 ms). It is good at near-duplicate text, weaker at meaning; a real multilingual embedding model replaces it when
the team chooses a provider. Similarity thresholds are per embedding method (see THRESHOLDS).
"""

import math
import re
import zlib

DIM = 384
METHOD = "hash-ngram-v1"

# Cosine thresholds for this method, calibrated on the history data (see tests/test_ai.py).
# The PRD values (0.85 link, 0.75 suggest) apply to semantic embedding models.
THRESHOLDS = {"hash-ngram-v1": {"auto_link": 0.80, "suggest": 0.65}}

_word_rx = re.compile(r"[\w\u0900-\u097F]+", re.UNICODE)


def _features(text: str) -> list[tuple[str, float]]:
    t = " ".join(_word_rx.findall(text.lower()))
    feats: list[tuple[str, float]] = [("w:" + w, 1.0) for w in t.split() if len(w) > 2]
    padded = f" {t} "
    for n in (3, 4, 5):
        feats += [("c:" + padded[i:i + n], 0.5) for i in range(len(padded) - n + 1)]
    return feats


def embed(text: str) -> list[float]:
    v = [0.0] * DIM
    for feat, weight in _features(text):
        h = zlib.crc32(feat.encode("utf-8"))
        v[h % DIM] += weight if (h >> 16) & 1 else -weight
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / norm for x in v]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def to_pg(v: list[float]) -> str:
    """pgvector text format."""
    return "[" + ",".join(f"{x:.6f}" for x in v) + "]"
