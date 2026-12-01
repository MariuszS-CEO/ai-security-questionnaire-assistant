"""Answer engines.

* ``LocalAnswerEngine`` - deterministic and extractive. It composes answers only from sentences
  that exist verbatim in retrieved evidence, so it cannot hallucinate. Used by default and
  whenever no model is configured (demo, tests, air-gapped installs).
* ``LLMAnswerEngine`` - LangChain chain (prompt | OpenAI-compatible chat model | JSON parser).
  Citations returned by the model are validated against the evidence actually supplied; on any
  error it falls back to the local engine.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Protocol

from langchain_core.documents import Document
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.output_parsers import JsonOutputParser

from app.core.config import Settings
from app.services.controls import ControlMatch
from app.services.prompts import ANSWER_PROMPT, format_evidence
from app.services.retrieval import BM25Index
from app.services.text import concept_groups, tokenize

log = logging.getLogger(__name__)

INSUFFICIENT_TEXT = (
    "Insufficient evidence: no supporting statement was found in the uploaded policies, SOC 2 "
    "or ISO 27001 documentation. This answer needs input from the security team before it can be "
    "submitted."
)

_YES_NO_START = re.compile(r"^\s*(do|does|is|are|have|has|can|will|was|were|did)\b", re.IGNORECASE)
_NEGATION = re.compile(r"\b(not|never|no|none|cannot|n't)\b", re.IGNORECASE)
_MD_NOISE = re.compile(r"\*\*|__|`|^>\s*")


@dataclass
class DraftAnswer:
    text: str
    citations: list[str]
    insufficient_evidence: bool
    engine: str
    coverage_text: str = ""
    partial: bool = False
    notes: list[str] = field(default_factory=list)


class AnswerEngine(Protocol):
    name: str

    def answer(
        self,
        question: str,
        question_ref: str,
        controls: list[ControlMatch],
        evidence: list[tuple[str, Document]],
    ) -> DraftAnswer: ...


_BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_SENT_BOUNDARY = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])")


def split_sentences(text: str) -> list[tuple[str, bool]]:
    """Split a chunk into (sentence, complete) pairs.

    Hard-wrapped lines are re-joined first. A sentence is *incomplete* when it starts mid-sentence
    (lower case, typical for the first piece of an overlapping chunk) or is cut off at the end of
    a chunk; incomplete sentences are never quoted as evidence.
    """
    out: list[tuple[str, bool]] = []
    for para in re.split(r"\n\s*\n", text):
        units: list[str] = []
        for line in para.splitlines():
            if not line.strip():
                continue
            if _BULLET.match(line) or not units:
                units.append(_BULLET.sub("", line).strip())
            else:
                units[-1] += " " + line.strip()
        for unit in units:
            for sent in _SENT_BOUNDARY.split(unit):
                sent = re.sub(r"\s+", " ", _MD_NOISE.sub("", sent)).strip()
                if not sent:
                    continue
                complete = sent[0].isupper() or sent[0].isdigit()
                complete = complete and sent[-1] in ".!?:"
                out.append((sent, complete))
    return out


class LocalAnswerEngine:
    """Extractive engine: quotes the most relevant complete evidence sentences and cites them.

    Guardrails against over-claiming:
    * if terms that appear nowhere in the documentation carry a large share of the question's
      meaning (e.g. "FedRAMP"), the answer is "insufficient evidence";
    * a minimum share of the question's informative terms must be covered;
    * "Yes." is only prefixed for yes/no questions with strong coverage, no undocumented terms
      and no negation in the leading sentence.
    """

    name = "local-extractive-v1"

    def __init__(
        self,
        index: BM25Index,
        max_sentences: int = 3,
        min_coverage: float = 0.35,
        yes_coverage: float = 0.6,
        relative_floor: float = 0.35,
        absent_limit: float = 0.3,
    ) -> None:
        self.index = index
        self.max_sentences = max_sentences
        self.min_coverage = min_coverage
        self.yes_coverage = yes_coverage
        self.relative_floor = relative_floor
        self.absent_limit = absent_limit

    def answer(self, question, question_ref, controls, evidence) -> DraftAnswer:  # type: ignore[no-untyped-def]
        q_terms = {t: self.index.term_idf(t) for t in tokenize(question, expand=True)}
        total_q = sum(q_terms.values()) or 1.0

        candidates: list[tuple[float, int, str, str, set[str], float]] = []
        top_chunk = max((float(d.metadata.get("score", 0.0)) for _, d in evidence), default=0.0) or 1.0
        for order, (label, doc) in enumerate(evidence):
            # Sentences from more relevant chunks are preferred over incidental keyword matches.
            chunk_weight = 0.5 + 0.5 * float(doc.metadata.get("score", 0.0)) / top_chunk
            for sent, complete in split_sentences(doc.page_content):
                if not complete or len(sent) < 25 or len(sent) > 600:
                    continue
                toks = set(tokenize(sent))
                matched = {t for t in q_terms if t in toks}
                if not matched:
                    continue
                score = chunk_weight * sum(q_terms[t] for t in matched) / total_q
                candidates.append((score, order, label, sent, matched, chunk_weight))
        candidates.sort(key=lambda c: (-c[0], c[1]))

        chosen: list[tuple[str, str]] = []
        covered: set[str] = set()

        def take(label: str, sent: str, matched: set[str]) -> None:
            chosen.append((label, sent))
            covered.update(matched)

        # Pass 1: multi-part questions ("Do you X? How often?") get the best sentence per part.
        parts = [p for p in re.split(r"(?<=\?)\s+", question) if tokenize(p, expand=True)]
        if len(parts) > 1:
            for part in parts:
                p_terms = {t: self.index.term_idf(t) for t in tokenize(part, expand=True)}
                p_total = sum(p_terms.values()) or 1.0
                best_part: tuple[float, str, str, set[str]] | None = None
                for _score, _order, label, sent, matched, weight in candidates:
                    if any(sent == s for _, s in chosen):
                        continue
                    p_cov = sum(w for t, w in p_terms.items() if t in matched) / p_total
                    if p_cov >= 0.3 and (best_part is None or p_cov * weight > best_part[0]):
                        best_part = (p_cov * weight, label, sent, matched)
                if best_part and len(chosen) < self.max_sentences:
                    take(best_part[1], best_part[2], best_part[3])

        # Pass 2: greedy by overall relevance, only adding sentences that cover new terms.
        best = candidates[0][0] if candidates else 0.0
        for score, _order, label, sent, matched, _weight in candidates:
            if len(chosen) >= self.max_sentences:
                break
            if any(sent == s for _, s in chosen):
                continue
            if chosen and (score < self.relative_floor * best or not (matched - covered)):
                continue
            take(label, sent, matched)

        # Pass 3: corroboration. If everything came from one document, add a strongly matching
        # sentence from an independent document (e.g. the SOC 2 test of the same control).
        doc_of = {label: doc.metadata.get("document_id") for label, doc in evidence}
        if chosen and len({doc_of[lbl] for lbl, _ in chosen}) == 1 and len(chosen) < self.max_sentences:
            first_doc = doc_of[chosen[0][0]]
            for score, _order, label, sent, matched, _weight in candidates:
                if doc_of[label] != first_doc and score >= 0.8 * best and sent not in {s for _, s in chosen}:
                    take(label, sent, matched)
                    break

        coverage = sum(q_terms[t] for t in covered) / total_q
        # Terms that appear nowhere in the uploaded documentation (e.g. "FedRAMP") cannot be
        # evidenced. If they carry a large share of the question's meaning, refuse to answer.
        absent = sorted(
            {
                head
                for head, group in concept_groups(question)
                if not any(self.index.in_corpus(t) for t in group)
            }
        )
        absent_share = sum(self.index.term_idf(t) for t in absent) / total_q
        if not chosen or coverage < self.min_coverage or absent_share >= self.absent_limit:
            reason = (
                f"Key term(s) not found anywhere in the documentation: {', '.join(absent)}."
                if absent_share >= self.absent_limit
                else f"Best evidence covered {coverage:.0%} of the question's key terms."
            )
            return DraftAnswer(
                text=INSUFFICIENT_TEXT,
                citations=[],
                insufficient_evidence=True,
                engine=self.name,
                notes=[reason],
            )
        notes = [f"Quoted evidence covers {coverage:.0%} of the question's key terms."]
        if absent:
            notes.append(f"Partial match: the documentation never mentions {', '.join(absent)}.")

        body = " ".join(f"{sent[:-1]} [{label}]{sent[-1]}" for label, sent in chosen)
        prefix = ""
        if (
            _YES_NO_START.match(question)
            and coverage >= self.yes_coverage
            and not absent
            and not _NEGATION.search(chosen[0][1])
        ):
            prefix = "Yes. "
        citations = list(dict.fromkeys(label for label, _ in chosen))
        return DraftAnswer(
            text=prefix + body,
            citations=citations,
            insufficient_evidence=False,
            engine=self.name,
            coverage_text=" ".join(s for _, s in chosen),
            partial=bool(absent),
            notes=notes,
        )


class LLMAnswerEngine:
    """OpenAI-compatible chat model wrapped in a LangChain runnable chain."""

    def __init__(self, llm: BaseChatModel, fallback: LocalAnswerEngine, company_name: str, model_name: str):
        self.chain = ANSWER_PROMPT | llm | JsonOutputParser()
        self.fallback = fallback
        self.company_name = company_name
        self.name = f"llm:{model_name}"

    def answer(self, question, question_ref, controls, evidence) -> DraftAnswer:  # type: ignore[no-untyped-def]
        labels = {label for label, _ in evidence}
        controls_text = ", ".join(f"{m.control.id} {m.control.name}" for m in controls) or "none mapped"
        try:
            raw = self.chain.invoke(
                {
                    "company_name": self.company_name,
                    "question_ref": question_ref,
                    "question": question,
                    "controls": controls_text,
                    "evidence": format_evidence(evidence),
                }
            )
            if not isinstance(raw, dict) or not isinstance(raw.get("answer"), str):
                raise ValueError("model returned an unexpected payload shape")
        except Exception as exc:  # network, auth, rate limit or malformed output
            log.warning("LLM answer failed (%s); using local engine", type(exc).__name__)
            draft = self.fallback.answer(question, question_ref, controls, evidence)
            draft.engine = f"{self.fallback.name} (fallback)"
            draft.notes.append("Language model unavailable; extractive fallback used.")
            return draft

        text: str = raw["answer"].strip()
        cited = [str(c) for c in raw.get("citations") or [] if str(c) in labels]
        # Remove any citation markers that refer to evidence the model was not given.
        text = re.sub(r"\[(E\d+)\]", lambda m: m.group(0) if m.group(1) in labels else "", text)
        for found in re.findall(r"\[(E\d+)\]", text):
            if found not in cited:
                cited.append(found)
        insufficient = bool(raw.get("insufficient_evidence")) or not cited
        notes = []
        if not cited and not raw.get("insufficient_evidence"):
            notes.append("Model answer had no valid citations; marked as insufficient evidence.")
        cited_text = " ".join(doc.page_content for label, doc in evidence if label in cited)
        return DraftAnswer(
            text=text or INSUFFICIENT_TEXT,
            citations=cited,
            insufficient_evidence=insufficient,
            engine=self.name,
            coverage_text=cited_text,
            notes=notes,
        )


def build_engine(settings: Settings, index: BM25Index, llm: BaseChatModel | None = None) -> AnswerEngine:
    local = LocalAnswerEngine(index)
    if llm is None and settings.llm_enabled:
        from langchain_openai import ChatOpenAI

        llm = ChatOpenAI(
            model=settings.llm_model,
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
            temperature=settings.llm_temperature,
            timeout=settings.llm_timeout_seconds,
            max_retries=2,
        )
    if llm is None:
        return local
    return LLMAnswerEngine(llm, local, settings.company_name, settings.llm_model or "custom")
