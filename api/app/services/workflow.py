"""Reviewer workflow: a small, explicit state machine with RBAC, separation of duties and audit."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import Principal, Role
from app.models import Answer, AnswerStatus, Questionnaire, QuestionnaireStatus
from app.services import audit

S = AnswerStatus

# from_status -> {to_status: minimum role}
TRANSITIONS: dict[str, dict[str, Role]] = {
    S.draft: {S.in_review: Role.editor},
    S.needs_changes: {S.in_review: Role.editor, S.draft: Role.editor},
    S.rejected: {S.draft: Role.editor},
    S.in_review: {
        S.approved: Role.reviewer,
        S.rejected: Role.reviewer,
        S.needs_changes: Role.reviewer,
        S.draft: Role.editor,
    },
    S.approved: {S.needs_changes: Role.reviewer},
}
NOTE_REQUIRED = {S.rejected, S.needs_changes}
EDITABLE = {S.draft, S.needs_changes, S.rejected}


class WorkflowError(Exception):
    def __init__(self, message: str, status_code: int = 409) -> None:
        super().__init__(message)
        self.status_code = status_code


def refresh_questionnaire_status(qn: Questionnaire) -> None:
    statuses = [q.answer.status for q in qn.questions if q.answer is not None]
    if not statuses:
        qn.status = QuestionnaireStatus.uploaded.value
    elif len(statuses) == len(qn.questions) and all(s == S.approved for s in statuses):
        qn.status = QuestionnaireStatus.completed.value
    elif any(s in (S.in_review, S.approved) for s in statuses):
        qn.status = QuestionnaireStatus.in_review.value
    else:
        qn.status = QuestionnaireStatus.answered.value


def transition(
    db: Session, answer: Answer, to_status: str, principal: Principal, note: str | None, settings: Settings
) -> Answer:
    current = answer.status
    allowed = TRANSITIONS.get(current, {})
    if to_status not in allowed:
        raise WorkflowError(f"Cannot move an answer from '{current}' to '{to_status}'")
    needed = allowed[to_status]
    if not principal.has(needed):
        raise WorkflowError(f"Moving to '{to_status}' requires role '{needed.name}'", status_code=403)
    if to_status in NOTE_REQUIRED and not (note and note.strip()):
        raise WorkflowError(f"A reviewer note is required for '{to_status}'", status_code=422)
    if (
        to_status == S.approved
        and answer.insufficient_evidence
        and not (answer.confidence_breakdown or {}).get("human_edited")
    ):
        raise WorkflowError(
            "This answer has no supporting evidence; a person must write or edit it before approval"
        )
    if (
        to_status == S.approved
        and settings.enforce_separation_of_duties
        and answer.last_edited_by == principal.subject
    ):
        raise WorkflowError("Separation of duties: you cannot approve an answer you last edited", 403)

    answer.status = to_status
    if to_status in (S.approved, S.rejected, S.needs_changes):
        answer.reviewed_by = principal.subject
        answer.reviewed_at = datetime.now(UTC)
    if note:
        answer.reviewer_notes = note.strip()[:4000]
    audit.record(
        db,
        entity_type="answer",
        entity_id=answer.id,
        action="answer.status_changed",
        actor=principal.subject,
        from_status=current,
        to_status=to_status,
        note=note,
    )
    refresh_questionnaire_status(answer.question.questionnaire)
    db.commit()
    return answer


def edit_answer(db: Session, answer: Answer, text: str, principal: Principal) -> Answer:
    if not principal.has(Role.editor):
        raise WorkflowError("Editing requires role 'editor'", status_code=403)
    if answer.status not in EDITABLE:
        raise WorkflowError(f"Answers in '{answer.status}' cannot be edited; move them to draft first")
    text = text.strip()
    if not text:
        raise WorkflowError("Answer text cannot be empty", status_code=422)
    previous = answer.status
    answer.answer_text = text[:8000]
    answer.version += 1
    answer.last_edited_by = principal.subject
    answer.status = S.draft
    breakdown = dict(answer.confidence_breakdown or {})
    breakdown["human_edited"] = True
    answer.confidence_breakdown = breakdown
    audit.record(
        db,
        entity_type="answer",
        entity_id=answer.id,
        action="answer.edited",
        actor=principal.subject,
        from_status=previous,
        to_status=S.draft,
        details={"version": answer.version},
    )
    refresh_questionnaire_status(answer.question.questionnaire)
    db.commit()
    return answer
