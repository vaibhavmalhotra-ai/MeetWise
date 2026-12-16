"""Small dependency-free BM25 over speaker turns, plus the lexical extractive floor.

The extractive floor ("top-k turns by BM25 as the summary") is the ROUGE sanity baseline from
proposal section 7. The v0.2 hybrid index (BM25 + embeddings over chunks) will replace this.
"""

from __future__ import annotations

import math
import re
from collections import Counter

from meetwise.schemas import Meeting

_TOKEN = re.compile(r"[a-z0-9]+")
# Very common words and QMSum transcription markers such as {vocalsound} / {disfmarker}.
# fmt: off
_STOP = {
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "did", "do", "for", "from", "had",
    "has", "have", "he", "her", "his", "i", "if", "in", "is", "it", "its", "me", "my", "of",
    "on", "or", "our", "she", "so", "that", "the", "their", "them", "they", "this", "to", "us",
    "was", "we", "were", "what", "when", "which", "who", "will", "with", "would", "you", "your",
    "about", "how", "why", "discuss", "discussed", "group", "meeting", "vocalsound",
    "disfmarker", "gap", "nonvocalsound", "pause", "um", "uh", "mm", "hmm",
}
# fmt: on


def tokenize(text: str) -> list[str]:
    return [w for w in _TOKEN.findall(text.lower()) if w not in _STOP]


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75) -> None:
        self.docs = docs
        self.k1, self.b = k1, b
        self.tf = [Counter(d) for d in docs]
        self.len = [len(d) for d in docs]
        self.avgdl = (sum(self.len) / len(docs)) if docs else 0.0
        df: Counter[str] = Counter()
        for d in docs:
            df.update(set(d))
        n = len(docs)
        self.idf = {w: math.log(1 + (n - f + 0.5) / (f + 0.5)) for w, f in df.items()}

    def scores(self, query: list[str]) -> list[float]:
        out = []
        for tf, dl in zip(self.tf, self.len, strict=True):
            s = 0.0
            for w in query:
                f = tf.get(w, 0)
                if f:
                    denom = f + self.k1 * (1 - self.b + self.b * dl / (self.avgdl or 1))
                    s += self.idf[w] * f * (self.k1 + 1) / denom
            out.append(s)
        return out


def lexical_baseline(
    meeting: Meeting, query: str, k: int = 10, max_words: int = 120
) -> tuple[str, list[str]]:
    """Extractive floor. Retrieves the top-k turns (their IDs are the 'evidence') and uses the
    best-scoring ones, up to `max_words`, in transcript order as the 'summary' text.
    Returns (text, retrieved turn IDs)."""
    index = BM25([tokenize(t.text) for t in meeting.turns])
    scores = index.scores(tokenize(query))
    ranked = sorted(range(len(scores)), key=lambda i: (-scores[i], i))[:k]
    chosen: list[int] = []
    words = 0
    for i in ranked:
        n = len(meeting.turns[i].text.split())
        if chosen and words + n > max_words:
            continue
        chosen.append(i)
        words += n
    text = " ".join(meeting.turns[i].text for i in sorted(chosen))
    return text, [meeting.turns[i].turn_id for i in sorted(ranked)]
