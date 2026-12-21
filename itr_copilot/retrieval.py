"""Tiny BM25 retriever over the markdown knowledge base. No external deps."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

KB_PATH = Path(__file__).parent / "knowledge" / "tax_kb.md"
_HEADING = re.compile(r"^## \[kb:([a-z0-9-]+)\] (.+)$", re.M)
_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = set("the a an of to in on for and or is are be by with as at it this that your you i my me do does can how what which".split())


@dataclass
class Chunk:
    id: str
    title: str
    text: str


def load_kb(path: Path = KB_PATH) -> list[Chunk]:
    raw = path.read_text(encoding="utf-8")
    matches = list(_HEADING.finditer(raw))
    chunks = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(raw)
        body = " ".join(raw[m.end():end].split())
        chunks.append(Chunk(id=m.group(1), title=m.group(2).strip(), text=body))
    return chunks


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP]


class BM25:
    def __init__(self, chunks: list[Chunk], k1: float = 1.4, b: float = 0.75):
        self.chunks = chunks
        self.docs = [tokenize(c.title + " " + c.title + " " + c.text) for c in chunks]
        self.avgdl = sum(map(len, self.docs)) / len(self.docs)
        self.tf = [Counter(d) for d in self.docs]
        df = Counter(t for d in self.docs for t in set(d))
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.k1, self.b = k1, b

    def search(self, query: str, k: int = 3) -> list[tuple[Chunk, float]]:
        q = tokenize(query)
        scores = []
        for i, tf in enumerate(self.tf):
            dl = len(self.docs[i])
            s = 0.0
            for t in q:
                if t in tf:
                    f = tf[t]
                    s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
            scores.append((self.chunks[i], s))
        scores.sort(key=lambda x: -x[1])
        return [x for x in scores[:k] if x[1] > 0]
