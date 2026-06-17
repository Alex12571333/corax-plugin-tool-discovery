"""Small lexical index for manifest-only capability search."""

from __future__ import annotations

from collections import Counter, defaultdict
import math
import re
from typing import Iterable

from .manifest import ToolManifest


_TOKEN_RE = re.compile(r"[a-zA-Zа-яА-Я0-9_.:-]+")


class ToolIndex:
    """A tiny BM25-like index over manifest metadata."""

    def __init__(self, manifests: Iterable[ToolManifest]) -> None:
        self.manifests = list(manifests)
        self._doc_tokens: dict[str, Counter[str]] = {}
        self._doc_freq: Counter[str] = Counter()
        for manifest in self.manifests:
            tokens = Counter(_tokenize(_manifest_text(manifest)))
            self._doc_tokens[manifest.id] = tokens
            for token in tokens:
                self._doc_freq[token] += 1

    def score(self, query: str, manifest: ToolManifest) -> float:
        query_tokens = _tokenize(query)
        if not query_tokens:
            return 0.0
        doc = self._doc_tokens.get(manifest.id, Counter())
        if not doc:
            return 0.0
        total_docs = max(1, len(self.manifests))
        score = 0.0
        for token in query_tokens:
            tf = doc[token]
            if tf <= 0:
                continue
            idf = math.log(1 + (total_docs - self._doc_freq[token] + 0.5) / (self._doc_freq[token] + 0.5))
            score += (1 + math.log(tf)) * idf
        return score

    def search(self, query: str, *, top_k: int = 10) -> list[tuple[ToolManifest, float]]:
        scored = [(manifest, self.score(query, manifest)) for manifest in self.manifests]
        scored.sort(key=lambda item: (-item[1], item[0].id))
        return scored[:top_k]


def query_tokens(query: str) -> set[str]:
    return set(_tokenize(query))


def _tokenize(text: str) -> list[str]:
    return [token.lower() for token in _TOKEN_RE.findall(text)]


def _manifest_text(manifest: ToolManifest) -> str:
    return " ".join(
        [
            manifest.id,
            manifest.name,
            manifest.description,
            " ".join(manifest.tags),
            " ".join(manifest.operations),
            " ".join(manifest.input_fields),
            " ".join(manifest.side_effects),
            manifest.permission_level,
            manifest.risk_level,
            manifest.capability_type,
        ]
    )
