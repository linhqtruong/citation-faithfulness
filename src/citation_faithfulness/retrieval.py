"""BM25 retrieval over the frozen corpus (SPEC sections 3 and 5).

Okapi BM25 (k1 = 1.5, b = 0.75) over document text, deterministic
with doc_id tie-breaking; every arm retrieves top-5 (SPEC section 5).
The implementation follows the sibling Project 10 pattern so the two
studies' retrieval layers are comparable.
"""

from __future__ import annotations

import math
import re
from collections import Counter

BM25_K1 = 1.5
BM25_B = 0.75
TOP_K = 5

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    """Tokenise `text` into lowercase alphanumeric tokens."""
    return _TOKEN_RE.findall(text.lower())


class BM25Index:
    """Okapi BM25 over a fixed document set."""

    def __init__(self, documents: dict[str, str]) -> None:
        """Index `documents` (doc_id -> text)."""
        self._tokens: dict[str, list[str]] = {d: tokenize(t) for d, t in documents.items()}
        self._lengths: dict[str, int] = {d: len(t) for d, t in self._tokens.items()}
        count = len(documents)
        self._avg_length = sum(self._lengths.values()) / count if count else 0.0
        doc_freq: Counter[str] = Counter()
        for tokens in self._tokens.values():
            doc_freq.update(set(tokens))
        self._idf: dict[str, float] = {
            term: math.log(1.0 + (count - freq + 0.5) / (freq + 0.5))
            for term, freq in doc_freq.items()
        }
        self._term_freq: dict[str, Counter[str]] = {d: Counter(t) for d, t in self._tokens.items()}

    def search(self, query: str, top_k: int = TOP_K) -> list[tuple[str, float]]:
        """Return the top-`top_k` (doc_id, score) pairs for `query`."""
        terms = set(tokenize(query))
        scored: list[tuple[str, float]] = []
        for doc_id, freq in self._term_freq.items():
            score = 0.0
            length = self._lengths[doc_id]
            for term in terms:
                tf = freq.get(term, 0)
                if tf:
                    denom = tf + BM25_K1 * (1.0 - BM25_B + BM25_B * length / self._avg_length)
                    score += self._idf.get(term, 0.0) * tf * (BM25_K1 + 1.0) / denom
            scored.append((doc_id, score))
        scored.sort(key=lambda item: (-item[1], item[0]))
        return scored[:top_k]
