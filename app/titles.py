"""Forgiving book-title matching (merged from the Codex prototype's best idea).

Customers rarely remember titles exactly: "The Library Midnight or something".
The rule: a title said correctly (or shortened) is a match; a title said in the
wrong word order or with one typo is only a *suggestion*, and the agent must
ask "Did you mean ...?" before acting on it. Ties are never guessed.
"""
from __future__ import annotations

import re
import unicodedata

ARTICLES = {"the", "a", "an", "and", "of"}


def tokens(text: str) -> list[str]:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"['’]", "", text)
    return [w for w in re.findall(r"[a-z0-9]+", text) if w not in ARTICLES]


def _one_edit(a: str, b: str) -> bool:
    if min(len(a), len(b)) < 4 or abs(len(a) - len(b)) > 1 or a == b:
        return False
    if len(a) > len(b):
        a, b = b, a
    i = next((k for k in range(len(a)) if a[k] != b[k]), len(a))
    if len(a) < len(b):
        return a[i:] == b[i + 1:]
    return a[i + 1:] == b[i + 1:] or (i + 1 < len(a) and a[i] == b[i + 1] and a[i + 1] == b[i] and a[i + 2:] == b[i + 2:])


def _contains_run(seq: list[str], run: list[str]) -> bool:
    n = len(run)
    return n > 0 and any(seq[i:i + n] == run for i in range(len(seq) - n + 1))


def classify(query: str, title: str) -> str | None:
    """Return 'match', 'suggest' or None for one title."""
    q, t = tokens(query), tokens(title)
    if not t or not q:
        return None
    if _contains_run(q, t):
        return "match"  # said correctly
    if len(t) >= 3 and any(_contains_run(q, t[i:i + 2]) for i in range(len(t) - 1)) and \
            sum(w in q for w in t) >= 2:
        return "match"  # a recognisable shortening, e.g. "Hail Mary"
    pool = list(q)
    missing = []
    for w in t:
        if w in pool:
            pool.remove(w)
        else:
            missing.append(w)
    if len(t) >= 2 and not missing:
        return "suggest"  # right words, wrong order
    if len(t) >= 2 and len(missing) == 1 and any(_one_edit(missing[0], w) for w in pool):
        return "suggest"  # one typo
    if len(t) == 1 and any(_one_edit(t[0], w) for w in q):
        return "suggest"
    return None


def match_titles(query: str, titles: list[str]) -> tuple[list[str], str | None]:
    """Return (exact matches, single suggestion or None)."""
    titles = list(dict.fromkeys(titles))
    found = [t for t in titles if classify(query, t) == "match"]
    if found:
        return found, None
    suggestions = [t for t in titles if classify(query, t) == "suggest"]
    return [], suggestions[0] if len(suggestions) == 1 else None
