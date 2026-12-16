"""Evaluation metrics: ROUGE against QMSum answers and evidence recall against gold turn spans."""

from __future__ import annotations

from collections.abc import Iterable
from statistics import mean

ROUGE_TYPES = ("rouge1", "rouge2", "rougeL")


def rouge_f1(prediction: str, reference: str) -> dict[str, float]:
    """ROUGE-1/2/L F1 (Porter stemming). Requires the `eval` extra (rouge-score)."""
    from rouge_score import rouge_scorer

    scorer = rouge_scorer.RougeScorer(list(ROUGE_TYPES), use_stemmer=True)
    s = scorer.score(reference, prediction)
    return {k: s[k].fmeasure for k in ROUGE_TYPES}


def evidence_recall(cited: Iterable[str], gold: Iterable[str]) -> float | None:
    """Share of gold turns that were cited/retrieved. None when there is no gold span."""
    gold_set = set(gold)
    if not gold_set:
        return None
    return len(gold_set & set(cited)) / len(gold_set)


def evidence_precision(cited: Iterable[str], gold: Iterable[str]) -> float | None:
    cited_set, gold_set = set(cited), set(gold)
    if not gold_set or not cited_set:
        return None
    return len(gold_set & cited_set) / len(cited_set)


def mean_or_none(values: Iterable[float | None]) -> float | None:
    vals = [v for v in values if v is not None]
    return round(mean(vals), 4) if vals else None
