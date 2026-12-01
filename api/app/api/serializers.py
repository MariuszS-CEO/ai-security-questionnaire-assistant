from __future__ import annotations

from app.models import Answer, AnswerStatus, Questionnaire
from app.schemas import AnswerOut, EvidenceOut, QuestionnaireDetailOut, QuestionnaireSummaryOut, QuestionOut


def answer_out(a: Answer) -> AnswerOut:
    return AnswerOut(
        id=a.id,
        question_id=a.question_id,
        answer_text=a.answer_text,
        status=a.status,
        confidence=a.confidence,
        confidence_band=a.confidence_band,
        confidence_breakdown=a.confidence_breakdown or {},
        controls=a.controls or [],
        engine=a.engine,
        insufficient_evidence=a.insufficient_evidence,
        reviewer_notes=a.reviewer_notes,
        last_edited_by=a.last_edited_by,
        reviewed_by=a.reviewed_by,
        reviewed_at=a.reviewed_at,
        version=a.version,
        updated_at=a.updated_at,
        evidence=[
            EvidenceOut(
                id=e.id,
                label=e.label,
                rank=e.rank,
                document_id=e.document_id,
                chunk_id=e.chunk_id,
                document_title=e.document.title,
                document_type=e.document.doc_type,
                section=e.section,
                page=e.page,
                score=e.score,
                excerpt=e.excerpt,
            )
            for e in a.evidence
        ],
    )


def _counts(qn: Questionnaire) -> dict[str, int]:
    answers = [q.answer for q in qn.questions if q.answer is not None]
    return {
        "question_count": len(qn.questions),
        "answered_count": len(answers),
        "approved_count": sum(1 for a in answers if a.status == AnswerStatus.approved),
    }


def questionnaire_summary(qn: Questionnaire) -> QuestionnaireSummaryOut:
    return QuestionnaireSummaryOut(
        id=qn.id,
        name=qn.name,
        customer=qn.customer,
        source_filename=qn.source_filename,
        status=qn.status,
        uploaded_by=qn.uploaded_by,
        created_at=qn.created_at,
        **_counts(qn),
    )


def questionnaire_detail(qn: Questionnaire) -> QuestionnaireDetailOut:
    summary = questionnaire_summary(qn)
    return QuestionnaireDetailOut(
        **summary.model_dump(),
        questions=[
            QuestionOut(
                id=q.id,
                position=q.position,
                external_ref=q.external_ref,
                section=q.section,
                text=q.text,
                answer=answer_out(q.answer) if q.answer else None,
            )
            for q in qn.questions
        ],
    )
