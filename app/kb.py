"""Tiny help-center retriever.

Each `## section` of each markdown article is one chunk. Scoring is a small
BM25-style keyword match with light stemming. Deliberately simple and
dependency-free: the point of the demo is *grounding* (the agent may only
answer policy questions from retrieved text), not retrieval quality.
Production would swap this for embeddings + a reranker behind the same API.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

KB_DIR = Path(__file__).parent / "data" / "help_center"

STOPWORDS = set(
    "a an the and or but if of to in on for with at by from is are was were be been do does did "
    "i me my you your we our it its this that these those can could would should will how what when "
    "where which who why much many any there their them they have has had get got am not no so".split()
)
SYNONYMS = {
    "cost": ["price", "fee"], "price": ["cost", "fee"], "fee": ["cost", "price"],
    "refund": ["return"], "return": ["refund"], "money": ["refund"],
    "deliver": ["ship", "shipping"], "delivery": ["shipping"], "arrive": ["shipping", "delivery"],
    "abroad": ["international"], "where": ["countries"], "countries": ["international"], "canada": ["international"], "uk": ["international"],
    "login": ["password", "sign"], "log": ["password", "sign"], "broken": ["damaged"],
    "ebook": ["ebooks", "digital"], "kindle": ["ebook", "digital"], "cancel": ["cancelling", "change"],
}


def _stem(tok: str) -> str:
    for suf in ("ing", "ed", "es", "s"):
        if len(tok) > 4 and tok.endswith(suf):
            return tok[: -len(suf)]
    return tok


def tokenize(text: str) -> list[str]:
    toks = [t for t in re.findall(r"[a-z0-9$]+", text.lower()) if t not in STOPWORDS]
    out: list[str] = []
    for t in toks:
        out.append(_stem(t))
        out.extend(_stem(s) for s in SYNONYMS.get(t, []))
    return out


@dataclass
class Chunk:
    article_id: str
    article_title: str
    section: str
    text: str
    tokens: list[str]


class HelpCenter:
    def __init__(self, kb_dir: Path = KB_DIR) -> None:
        self.chunks: list[Chunk] = []
        for path in sorted(kb_dir.glob("*.md")):
            title, section, buf = path.stem, None, []
            for line in path.read_text().splitlines() + ["## __end__"]:
                if line.startswith("# "):
                    title = line[2:].strip()
                elif line.startswith("## "):
                    if section and buf:
                        text = " ".join(buf).strip()
                        self.chunks.append(Chunk(path.stem, title, section, text,
                                                 tokenize(section + " " + section + " " + text)))
                    section, buf = line[3:].strip(), []
                elif line.strip():
                    buf.append(line.strip())
        n = len(self.chunks)
        df: dict[str, int] = {}
        for c in self.chunks:
            for t in set(c.tokens):
                df[t] = df.get(t, 0) + 1
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}
        self.avg_len = sum(len(c.tokens) for c in self.chunks) / max(n, 1)

    def search(self, query: str, k: int = 3) -> list[dict]:
        q = set(tokenize(query))
        scored = []
        for c in self.chunks:
            tf: dict[str, int] = {}
            for t in c.tokens:
                tf[t] = tf.get(t, 0) + 1
            s = 0.0
            for t in q:
                if t in tf:
                    f = tf[t]
                    s += self.idf.get(t, 0) * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * len(c.tokens) / self.avg_len))
            if s > 0:
                scored.append((s, c))
        scored.sort(key=lambda x: -x[0])
        return [
            {"article": c.article_title, "section": c.section, "text": c.text, "score": round(s, 2)}
            for s, c in scored[:k]
        ]
