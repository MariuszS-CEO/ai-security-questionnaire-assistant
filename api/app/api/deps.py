from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Answer, EvidenceReference, Question, Questionnaire


def load_questionnaire(db: Session, questionnaire_id: str) -> Questionnaire:
    qn = db.scalar(
        select(Questionnaire)
        .where(Questionnaire.id == questionnaire_id)
        .options(
            selectinload(Questionnaire.questions)
            .selectinload(Question.answer)
            .selectinload(Answer.evidence)
            .selectinload(EvidenceReference.document)
        )
    )
    if qn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Questionnaire not found")
    return qn


def load_answer(db: Session, answer_id: str) -> Answer:
    answer = db.scalar(
        select(Answer)
        .where(Answer.id == answer_id)
        .options(selectinload(Answer.evidence).selectinload(EvidenceReference.document))
    )
    if answer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Answer not found")
    return answer
