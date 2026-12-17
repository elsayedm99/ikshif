"""Offline retrieval over the clinic's own documents.

A small BM25 index over Markdown files, split by heading. It needs no
embeddings model and no network, works for Arabic and English, and every
answer can point back to the exact section it came from.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .arabic import tokenize

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.MULTILINE)


@dataclass(frozen=True)
class Chunk:
    source: str  # file name
    heading: str
    text: str

    @property
    def citation(self) -> str:
        return f"{self.source} § {self.heading}" if self.heading else self.source


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float

    @property
    def text(self) -> str:
        return self.chunk.text

    @property
    def citation(self) -> str:
        return self.chunk.citation

    def public(self, number: int) -> dict:
        return {
            "n": number,
            "citation": self.citation,
            "source": self.chunk.source,
            "heading": self.chunk.heading,
            "excerpt": self.text[:280],
        }


def split_markdown(source: str, markdown: str, max_chars: int = 1200) -> list[Chunk]:
    """Split a Markdown document into one chunk per section (long sections are split further)."""
    matches = list(_HEADING.finditer(markdown))
    sections: list[tuple[str, str]] = []
    if not matches:
        sections.append(("", markdown))
    else:
        if matches[0].start() > 0:
            sections.append(("", markdown[: matches[0].start()]))
        for i, m in enumerate(matches):
            end = matches[i + 1].start() if i + 1 < len(matches) else len(markdown)
            sections.append((m.group(2).strip(), markdown[m.end() : end]))

    chunks: list[Chunk] = []
    for heading, body in sections:
        body = body.strip()
        if not body:
            continue
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
        current = ""
        for para in paragraphs:
            if current and len(current) + len(para) > max_chars:
                chunks.append(Chunk(source, heading, current))
                current = ""
            current = f"{current}\n\n{para}" if current else para
        if current:
            chunks.append(Chunk(source, heading, current))
    return chunks


class BM25Index:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75) -> None:
        self.chunks = chunks
        self.k1, self.b = k1, b
        # Index heading words too, so a question that names a section finds it.
        self._docs = [Counter(tokenize(f"{c.heading} {c.text}")) for c in chunks]
        self._lengths = [sum(d.values()) for d in self._docs]
        self._avg = (sum(self._lengths) / len(self._lengths)) if self._lengths else 0.0
        df: Counter[str] = Counter()
        for doc in self._docs:
            df.update(doc.keys())
        n = len(chunks)
        self._idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def __len__(self) -> int:
        return len(self.chunks)

    def search(self, query: str, k: int = 4, min_score: float = 0.5) -> list[Hit]:
        terms = tokenize(query)
        if not terms or not self.chunks:
            return []
        scores = []
        for doc, length, chunk in zip(self._docs, self._lengths, self.chunks, strict=True):
            score = 0.0
            for t in terms:
                tf = doc.get(t, 0)
                if not tf:
                    continue
                norm = tf + self.k1 * (1 - self.b + self.b * length / (self._avg or 1))
                score += self._idf.get(t, 0.0) * tf * (self.k1 + 1) / norm
            if score >= min_score:
                scores.append(Hit(chunk, round(score, 3)))
        scores.sort(key=lambda h: h.score, reverse=True)
        return scores[:k]

    @classmethod
    def from_dirs(cls, dirs: list[Path]) -> BM25Index:
        chunks: list[Chunk] = []
        for d in dirs:
            d = Path(d)
            if not d.is_dir():
                continue
            for path in sorted(d.rglob("*.md")):
                chunks.extend(split_markdown(path.name, path.read_text(encoding="utf-8")))
        return cls(chunks)
