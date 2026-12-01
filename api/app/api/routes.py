"""HTTP API (v1). Interactive docs are served at /docs (Swagger) and /redoc."""

from __future__ import annotations

import re
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import load_answer, load_questionnaire
from app.api.serializers import answer_out, questionnaire_detail, questionnaire_summary
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.security import Principal, Role, get_principal, require
from app.models import Answer, AnswerStatus, AuditEvent, Document, Question, Questionnaire
from app.schemas import (
    AnswerEdit,
    AnswerOut,
    AuditEventOut,
    BulkTransitionOut,
    BulkTransitionRequest,
    ControlOut,
    DocumentDetailOut,
    DocumentOut,
    DocumentUploadOut,
    EngineInfo,
    GenerateOut,
    GenerateRequest,
    MeOut,
    QuestionnaireDetailOut,
    QuestionnaireSummaryOut,
    TransitionRequest,
)
from app.services import audit
from app.services.answering import generate_answers
from app.services.controls import load_catalog
from app.services.dashboard import build_dashboard
from app.services.document_parser import DocumentParseError
from app.services.export import build_workbook
from app.services.ingestion import ingest_document, ingest_questionnaire
from app.services.questionnaire_parser import QuestionnaireParseError
from app.services.uploads import DOCUMENT_EXTENSIONS, QUESTIONNAIRE_EXTENSIONS, read_validated
from app.services.workflow import WorkflowError, edit_answer, transition

router = APIRouter(prefix="/api/v1")

DocType = Literal["policy", "soc2_report", "iso27001", "other"]


def _workflow_error(exc: WorkflowError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


# --------------------------------------------------------------------------- identity / meta
@router.get("/me", response_model=MeOut, tags=["meta"])
def me(principal: Principal = Depends(get_principal)) -> MeOut:
    return MeOut(subject=principal.subject, role=principal.role.name)


@router.get("/engine", response_model=EngineInfo, tags=["meta"])
def engine_info(
    _: Principal = Depends(require(Role.viewer)), settings: Settings = Depends(get_settings)
) -> EngineInfo:
    return EngineInfo(
        provider=settings.llm_provider if settings.llm_enabled else "local",
        llm_enabled=settings.llm_enabled,
        model=settings.llm_model if settings.llm_enabled else None,
        company_name=settings.company_name,
    )


@router.get("/controls", response_model=list[ControlOut], tags=["meta"])
def list_controls(_: Principal = Depends(require(Role.viewer))) -> list[ControlOut]:
    return [
        ControlOut(
            id=c.id,
            name=c.name,
            domain=c.domain,
            soc2=list(c.soc2),
            iso27001=list(c.iso27001),
            keywords=list(c.keywords),
        )
        for c in load_catalog()
    ]


# --------------------------------------------------------------------------- documents
@router.post("/documents", response_model=DocumentUploadOut, status_code=201, tags=["documents"])
async def upload_document(
    response: Response,
    file: UploadFile = File(..., description="Markdown, text or PDF"),
    doc_type: DocType = Form(..., description="policy | soc2_report | iso27001 | other"),
    title: str | None = Form(default=None, max_length=255),
    principal: Principal = Depends(require(Role.editor)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DocumentUploadOut:
    upload = await read_validated(file, DOCUMENT_EXTENSIONS, settings.max_upload_bytes)
    try:
        doc, created = ingest_document(db, upload, doc_type, title, principal.subject, settings)
    except DocumentParseError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not created:
        response.status_code = status.HTTP_200_OK
    return DocumentUploadOut(document=DocumentOut.model_validate(doc), created=created)


@router.get("/documents", response_model=list[DocumentOut], tags=["documents"])
def list_documents(
    doc_type: DocType | None = None,
    _: Principal = Depends(require(Role.viewer)),
    db: Session = Depends(get_db),
) -> list[Document]:
    stmt = select(Document).order_by(Document.created_at.desc())
    if doc_type:
        stmt = stmt.where(Document.doc_type == doc_type)
    return list(db.scalars(stmt).all())


@router.get("/documents/{document_id}", response_model=DocumentDetailOut, tags=["documents"])
def get_document(
    document_id: str, _: Principal = Depends(require(Role.viewer)), db: Session = Depends(get_db)
) -> Document:
    doc = db.scalar(select(Document).where(Document.id == document_id).options(selectinload(Document.chunks)))
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.delete("/documents/{document_id}", status_code=204, tags=["documents"])
def delete_document(
    document_id: str, principal: Principal = Depends(require(Role.admin)), db: Session = Depends(get_db)
) -> Response:
    doc = db.get(Document, document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    in_use = db.scalar(
        select(func.count())
        .select_from(Answer)
        .where(Answer.status == AnswerStatus.approved, Answer.evidence.any(document_id=document_id))
    )
    if in_use:
        raise HTTPException(
            status_code=409, detail="Document is cited by approved answers; reopen them first"
        )
    audit.record(
        db,
        entity_type="document",
        entity_id=doc.id,
        action="document.deleted",
        actor=principal.subject,
        details={"title": doc.title, "sha256": doc.sha256},
    )
    db.delete(doc)
    db.commit()
    return Response(status_code=204)


# --------------------------------------------------------------------------- questionnaires
@router.post(
    "/questionnaires", response_model=QuestionnaireSummaryOut, status_code=201, tags=["questionnaires"]
)
async def upload_questionnaire(
    file: UploadFile = File(..., description="CSV, XLSX or JSON"),
    name: str | None = Form(default=None, max_length=255),
    customer: str | None = Form(default=None, max_length=255),
    principal: Principal = Depends(require(Role.editor)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> QuestionnaireSummaryOut:
    upload = await read_validated(file, QUESTIONNAIRE_EXTENSIONS, settings.max_upload_bytes)
    try:
        qn = ingest_questionnaire(db, upload, name, customer, principal.subject, settings)
    except QuestionnaireParseError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return questionnaire_summary(load_questionnaire(db, qn.id))


@router.get("/questionnaires", response_model=list[QuestionnaireSummaryOut], tags=["questionnaires"])
def list_questionnaires(
    _: Principal = Depends(require(Role.viewer)), db: Session = Depends(get_db)
) -> list[QuestionnaireSummaryOut]:
    rows = db.scalars(
        select(Questionnaire)
        .options(selectinload(Questionnaire.questions).selectinload(Question.answer))
        .order_by(Questionnaire.created_at.desc())
    ).all()
    return [questionnaire_summary(q) for q in rows]


@router.get(
    "/questionnaires/{questionnaire_id}", response_model=QuestionnaireDetailOut, tags=["questionnaires"]
)
def get_questionnaire(
    questionnaire_id: str, _: Principal = Depends(require(Role.viewer)), db: Session = Depends(get_db)
) -> QuestionnaireDetailOut:
    return questionnaire_detail(load_questionnaire(db, questionnaire_id))


@router.post(
    "/questionnaires/{questionnaire_id}/generate", response_model=GenerateOut, tags=["questionnaires"]
)
def generate(
    questionnaire_id: str,
    body: GenerateRequest | None = None,
    principal: Principal = Depends(require(Role.editor)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GenerateOut:
    qn = load_questionnaire(db, questionnaire_id)
    summary = generate_answers(db, qn, settings, principal.subject, regenerate=bool(body and body.regenerate))
    return GenerateOut(**summary.__dict__)


@router.post(
    "/questionnaires/{questionnaire_id}/transition", response_model=BulkTransitionOut, tags=["review"]
)
def bulk_transition(
    questionnaire_id: str,
    body: BulkTransitionRequest,
    principal: Principal = Depends(require(Role.editor)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BulkTransitionOut:
    qn = load_questionnaire(db, questionnaire_id)
    wanted = set(body.answer_ids) if body.answer_ids else None
    updated: list[str] = []
    skipped: dict[str, str] = {}
    for q in qn.questions:
        a = q.answer
        if a is None or (wanted is not None and a.id not in wanted):
            continue
        if a.status == body.to_status:
            continue
        try:
            transition(db, a, body.to_status, principal, body.note, settings)
            updated.append(a.id)
        except WorkflowError as exc:
            skipped[a.id] = str(exc)
    return BulkTransitionOut(updated=updated, skipped=skipped)


_FILENAME_SAFE = re.compile(r"[^A-Za-z0-9_-]+")


@router.get("/questionnaires/{questionnaire_id}/export", tags=["export"])
def export_questionnaire(
    questionnaire_id: str,
    mode: Literal["draft", "final"] = Query(default="draft"),
    principal: Principal = Depends(require(Role.viewer)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    qn = load_questionnaire(db, questionnaire_id)
    final = mode == "final"
    if final:
        not_approved = [
            q for q in qn.questions if q.answer is None or q.answer.status != AnswerStatus.approved
        ]
        if not_approved:
            raise HTTPException(
                status_code=409,
                detail=f"Final export requires every answer to be approved ({len(not_approved)} outstanding)",
            )
    content = build_workbook(qn, final=final, company_name=settings.company_name)
    audit.record(
        db,
        entity_type="questionnaire",
        entity_id=qn.id,
        action=f"questionnaire.exported.{mode}",
        actor=principal.subject,
    )
    db.commit()
    stem = _FILENAME_SAFE.sub("_", qn.name)[:80] or "questionnaire"
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{stem}_{mode}.xlsx"'},
    )


@router.get("/questionnaires/{questionnaire_id}/audit", response_model=list[AuditEventOut], tags=["review"])
def questionnaire_audit(
    questionnaire_id: str, _: Principal = Depends(require(Role.viewer)), db: Session = Depends(get_db)
) -> list[AuditEvent]:
    qn = load_questionnaire(db, questionnaire_id)
    ids = [qn.id] + [q.answer.id for q in qn.questions if q.answer]
    return list(
        db.scalars(
            select(AuditEvent).where(AuditEvent.entity_id.in_(ids)).order_by(AuditEvent.created_at)
        ).all()
    )


# --------------------------------------------------------------------------- answers / review
@router.get("/answers/{answer_id}", response_model=AnswerOut, tags=["review"])
def get_answer(
    answer_id: str, _: Principal = Depends(require(Role.viewer)), db: Session = Depends(get_db)
) -> AnswerOut:
    return answer_out(load_answer(db, answer_id))


@router.patch("/answers/{answer_id}", response_model=AnswerOut, tags=["review"])
def update_answer(
    answer_id: str,
    body: AnswerEdit,
    principal: Principal = Depends(require(Role.editor)),
    db: Session = Depends(get_db),
) -> AnswerOut:
    answer = load_answer(db, answer_id)
    try:
        edit_answer(db, answer, body.answer_text, principal)
    except WorkflowError as exc:
        raise _workflow_error(exc) from exc
    return answer_out(load_answer(db, answer_id))


@router.post("/answers/{answer_id}/transition", response_model=AnswerOut, tags=["review"])
def transition_answer(
    answer_id: str,
    body: TransitionRequest,
    principal: Principal = Depends(require(Role.editor)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AnswerOut:
    answer = load_answer(db, answer_id)
    try:
        transition(db, answer, body.to_status, principal, body.note, settings)
    except WorkflowError as exc:
        raise _workflow_error(exc) from exc
    return answer_out(load_answer(db, answer_id))


@router.get("/answers/{answer_id}/audit", response_model=list[AuditEventOut], tags=["review"])
def answer_audit(
    answer_id: str, _: Principal = Depends(require(Role.viewer)), db: Session = Depends(get_db)
) -> list[AuditEvent]:
    load_answer(db, answer_id)
    return list(
        db.scalars(
            select(AuditEvent).where(AuditEvent.entity_id == answer_id).order_by(AuditEvent.created_at)
        ).all()
    )


# --------------------------------------------------------------------------- dashboard
@router.get("/dashboard", tags=["dashboard"])
def dashboard(_: Principal = Depends(require(Role.viewer)), db: Session = Depends(get_db)) -> dict:
    return build_dashboard(db)
