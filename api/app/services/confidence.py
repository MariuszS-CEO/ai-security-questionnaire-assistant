"""Explainable confidence scoring.

The score is a weighted blend of four observable signals, each in [0, 1]:

* retrieval_strength - how strongly the best cited excerpt matched the question (BM25, squashed)
* evidence_coverage  - share of the question's informative terms (IDF weighted) that appear in
                       the cited evidence
* control_match      - how clearly the question maps to a catalog control
* corroboration      - number of distinct source documents cited (1 doc = 1/3, 3+ docs = 1)

Answers flagged as insufficient evidence are capped at 0.25, and partial matches (the question
uses terms that appear nowhere in the documentation) are capped at 0.45. Nothing here is a model
"self-reported" probability; every component can be recomputed from stored data.
"""

from __future__ import annotations

from dataclasses import dataclass

from langchain_core.documents import Document

from app.services.controls import ControlMatch
from app.services.retrieval import BM25Index
from app.services.text import tokenize

WEIGHTS = {
    "retrieval_strength": 0.35,
    "evidence_coverage": 0.35,
    "control_match": 0.15,
    "corroboration": 0.15,
}
INSUFFICIENT_CAP = 0.25
PARTIAL_CAP = 0.45
RETRIEVAL_HALF_POINT = 8.0  # BM25 score at which retrieval_strength = 0.5


@dataclass(frozen=True)
class ConfidenceResult:
    score: float
    band: str
    components: dict[str, float]
    explanation: list[str]

    def as_dict(self) -> dict:
        return {
            "score": self.score,
            "band": self.band,
            "weights": WEIGHTS,
            "components": self.components,
            "explanation": self.explanation,
        }


def band_for(score: float) -> str:
    if score >= 0.75:
        return "high"
    if score >= 0.5:
        return "medium"
    return "low"


def score_answer(
    question: str,
    cited: list[Document],
    controls: list[ControlMatch],
    insufficient: bool,
    index: BM25Index,
    partial: bool = False,
) -> ConfidenceResult:
    top = max((float(d.metadata.get("score", 0.0)) for d in cited), default=0.0)
    retrieval = top / (top + RETRIEVAL_HALF_POINT) if top > 0 else 0.0

    q_terms = {t: index.term_idf(t) for t in tokenize(question, expand=True)}
    ev_terms = set(tokenize(" ".join(f"{d.metadata.get('section') or ''} {d.page_content}" for d in cited)))
    total = sum(q_terms.values()) or 1.0
    coverage = sum(w for t, w in q_terms.items() if t in ev_terms) / total

    control = min(1.0, controls[0].score / 3.0) if controls else 0.0
    distinct_docs = len({d.metadata.get("document_id") for d in cited})
    corroboration = min(distinct_docs, 3) / 3.0

    components = {
        "retrieval_strength": round(retrieval, 3),
        "evidence_coverage": round(coverage, 3),
        "control_match": round(control, 3),
        "corroboration": round(corroboration, 3),
    }
    raw = sum(WEIGHTS[k] * v for k, v in components.items())
    explanation = [
        f"Best cited excerpt BM25 score {top:.2f} -> retrieval strength {retrieval:.2f}.",
        f"Cited evidence covers {coverage:.0%} of the question's informative terms.",
        (
            f"Mapped to {controls[0].control.id} via: {', '.join(controls[0].matched_keywords)}."
            if controls
            else "No catalog control matched the question."
        ),
        f"{distinct_docs} distinct source document(s) cited.",
    ]
    if insufficient:
        raw = min(raw, INSUFFICIENT_CAP)
        explanation.append(f"Insufficient evidence: score capped at {INSUFFICIENT_CAP}.")
    elif partial:
        raw = min(raw, PARTIAL_CAP)
        explanation.append(
            f"Partial match: some question terms are not in the documentation; capped at {PARTIAL_CAP}."
        )
    score = round(raw, 2)
    return ConfidenceResult(score=score, band=band_for(score), components=components, explanation=explanation)
