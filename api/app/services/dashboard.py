"""Executive dashboard aggregates."""

from __future__ import annotations

from collections import Counter

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import Answer, AnswerStatus, Document, DocumentType, Question, Questionnaire
from app.services.controls import load_catalog

CONFIDENCE_BUCKETS = [(0.0, 0.25), (0.25, 0.5), (0.5, 0.75), (0.75, 1.01)]


def build_dashboard(db: Session, low_confidence_threshold: float = 0.5) -> dict:
    status_counts = Counter({s.value: 0 for s in AnswerStatus})
    for status, n in db.execute(select(Answer.status, func.count()).group_by(Answer.status)).all():
        status_counts[status] = n

    answers = db.scalars(
        select(Answer).options(selectinload(Answer.question).selectinload(Question.questionnaire))
    ).all()
    total_questions = db.scalar(select(func.count()).select_from(Question)) or 0

    buckets = []
    for lo, hi in CONFIDENCE_BUCKETS:
        label = f"{int(lo * 100)}-{min(int(hi * 100), 100)}%"
        buckets.append({"bucket": label, "count": sum(1 for a in answers if lo <= a.confidence < hi)})

    attention = sorted(
        (a for a in answers if a.insufficient_evidence or a.confidence < low_confidence_threshold),
        key=lambda a: a.confidence,
    )
    attention_items = [
        {
            "answer_id": a.id,
            "questionnaire_id": a.question.questionnaire_id,
            "questionnaire": a.question.questionnaire.name,
            "ref": a.question.external_ref or f"Q{a.question.position}",
            "question": a.question.text,
            "confidence": a.confidence,
            "insufficient_evidence": a.insufficient_evidence,
            "status": a.status,
        }
        for a in attention[:25]
    ]

    # Framework coverage: of the SOC 2 criteria / ISO controls touched by questions, how many
    # are backed by at least one answer with cited evidence.
    catalog = {c.id: c for c in load_catalog()}
    framework: dict[str, dict[str, set[str]]] = {
        "SOC 2": {"asked": set(), "evidenced": set()},
        "ISO 27001": {"asked": set(), "evidenced": set()},
    }
    for a in answers:
        for cid in a.controls or []:
            c = catalog.get(cid)
            if not c:
                continue
            for fw, refs in (("SOC 2", c.soc2), ("ISO 27001", c.iso27001)):
                framework[fw]["asked"].update(refs)
                if not a.insufficient_evidence:
                    framework[fw]["evidenced"].update(refs)
    coverage = [
        {
            "framework": fw,
            "requirements_in_scope": len(v["asked"]),
            "requirements_evidenced": len(v["evidenced"]),
            "coverage": round(len(v["evidenced"]) / len(v["asked"]), 3) if v["asked"] else 0.0,
            "gaps": sorted(v["asked"] - v["evidenced"]),
        }
        for fw, v in framework.items()
    ]

    docs_by_type = Counter({t.value: 0 for t in DocumentType})
    for t, n in db.execute(select(Document.doc_type, func.count()).group_by(Document.doc_type)).all():
        docs_by_type[t] = n

    questionnaires = []
    for qn in db.scalars(
        select(Questionnaire)
        .options(selectinload(Questionnaire.questions).selectinload(Question.answer))
        .order_by(Questionnaire.created_at.desc())
        .limit(20)
    ).all():
        ans = [q.answer for q in qn.questions if q.answer]
        questionnaires.append(
            {
                "id": qn.id,
                "name": qn.name,
                "customer": qn.customer,
                "status": qn.status,
                "questions": len(qn.questions),
                "answered": len(ans),
                "approved": sum(1 for a in ans if a.status == AnswerStatus.approved),
                "avg_confidence": round(sum(a.confidence for a in ans) / len(ans), 3) if ans else None,
            }
        )

    answered = len(answers)
    return {
        "totals": {
            "questionnaires": db.scalar(select(func.count()).select_from(Questionnaire)) or 0,
            "questions": total_questions,
            "answered": answered,
            "unanswered": total_questions - answered,
            "insufficient_evidence": sum(1 for a in answers if a.insufficient_evidence),
            "approved": status_counts[AnswerStatus.approved.value],
            "average_confidence": round(sum(a.confidence for a in answers) / answered, 3)
            if answered
            else None,
            "documents": sum(docs_by_type.values()),
        },
        "answers_by_status": dict(status_counts),
        "confidence_distribution": buckets,
        "needs_attention": attention_items,
        "framework_coverage": coverage,
        "documents_by_type": dict(docs_by_type),
        "questionnaires": questionnaires,
    }
