"""The core workflow: map controls -> retrieve evidence -> draft answer -> score -> persist."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from langchain_core.documents import Document
from langchain_core.language_models.chat_models import BaseChatModel
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import (
    Answer,
    AnswerStatus,
    EvidenceReference,
    Question,
    Questionnaire,
    QuestionnaireStatus,
)
from app.services import audit
from app.services.confidence import score_answer
from app.services.controls import map_controls
from app.services.engines import AnswerEngine, build_engine
from app.services.retrieval import BM25Index, ComplianceRetriever, build_index

log = logging.getLogger(__name__)

LOCKED_STATUSES = {AnswerStatus.approved.value, AnswerStatus.in_review.value}


@dataclass
class GenerationSummary:
    questionnaire_id: str
    generated: int
    skipped_locked: int
    insufficient: int
    engine: str


def _retrieval_query(question: Question, controls) -> str:  # type: ignore[no-untyped-def]
    parts = [question.text]
    if question.section:
        parts.append(question.section)
    parts.extend(m.control.name for m in controls[:1])
    return " ".join(parts)


def answer_question(
    db: Session,
    question: Question,
    engine: AnswerEngine,
    retriever: ComplianceRetriever,
    index: BM25Index,
    actor: str,
) -> Answer:
    controls = map_controls(question.text + " " + (question.section or ""))
    retrieved: list[Document] = retriever.invoke(_retrieval_query(question, controls))
    labeled = [(f"E{i}", d) for i, d in enumerate(retrieved, start=1)]
    ref = question.external_ref or f"Q{question.position}"
    draft = engine.answer(question.text, ref, controls, labeled)
    cited_docs = [d for label, d in labeled if label in draft.citations]
    conf = score_answer(
        question.text, cited_docs, controls, draft.insufficient_evidence, index, draft.partial
    )

    breakdown = conf.as_dict()
    breakdown["engine_notes"] = draft.notes
    breakdown["controls"] = [
        {
            "id": m.control.id,
            "name": m.control.name,
            "soc2": list(m.control.soc2),
            "iso27001": list(m.control.iso27001),
            "matched_keywords": list(m.matched_keywords),
            "score": m.score,
        }
        for m in controls
    ]

    answer = question.answer
    previous_status = answer.status if answer else None
    if answer is None:
        answer = Answer(question=question, answer_text=draft.text, engine=draft.engine)
        db.add(answer)
    else:
        answer.evidence.clear()
        answer.version += 1
    answer.answer_text = draft.text
    answer.engine = draft.engine
    answer.status = AnswerStatus.draft.value
    answer.confidence = conf.score
    answer.confidence_band = conf.band
    answer.confidence_breakdown = breakdown
    answer.controls = [m.control.id for m in controls]
    answer.insufficient_evidence = draft.insufficient_evidence
    answer.last_edited_by = "system"
    answer.reviewed_by = None
    answer.reviewed_at = None
    for rank, (label, doc) in enumerate(((lbl, d) for lbl, d in labeled if lbl in draft.citations), start=1):
        md = doc.metadata
        answer.evidence.append(
            EvidenceReference(
                document_id=md["document_id"],
                chunk_id=md["chunk_id"],
                label=label,
                rank=rank,
                score=float(md["score"]),
                section=md.get("section"),
                page=md.get("page"),
                excerpt=doc.page_content[:1200],
            )
        )
    db.flush()
    audit.record(
        db,
        entity_type="answer",
        entity_id=answer.id,
        action="answer.generated",
        actor=actor,
        from_status=previous_status,
        to_status=answer.status,
        details={"engine": draft.engine, "confidence": conf.score, "citations": draft.citations},
    )
    return answer


def generate_answers(
    db: Session,
    questionnaire: Questionnaire,
    settings: Settings,
    actor: str,
    regenerate: bool = False,
    llm: BaseChatModel | None = None,
) -> GenerationSummary:
    index = build_index(db)
    retriever = ComplianceRetriever(index=index, k=settings.retrieval_top_k)
    engine = build_engine(settings, index, llm=llm)
    generated = skipped = insufficient = 0
    for question in questionnaire.questions:
        existing = question.answer
        if existing is not None and (existing.status in LOCKED_STATUSES or not regenerate):
            skipped += 1
            continue
        answer = answer_question(db, question, engine, retriever, index, actor)
        generated += 1
        insufficient += int(answer.insufficient_evidence)
    if questionnaire.status == QuestionnaireStatus.uploaded.value:
        questionnaire.status = QuestionnaireStatus.answered.value
    audit.record(
        db,
        entity_type="questionnaire",
        entity_id=questionnaire.id,
        action="questionnaire.generated",
        actor=actor,
        details={
            "generated": generated,
            "skipped": skipped,
            "insufficient": insufficient,
            "engine": engine.name,
        },
    )
    db.commit()
    log.info("generated %s answers for questionnaire %s", generated, questionnaire.id)
    return GenerationSummary(questionnaire.id, generated, skipped, insufficient, engine.name)
