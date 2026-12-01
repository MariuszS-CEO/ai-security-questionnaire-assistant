"""Pydantic API schemas (response models are the public contract, see docs/api.md)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class DocumentOut(ORM):
    id: str
    title: str
    filename: str
    doc_type: str
    content_type: str
    sha256: str
    size_bytes: int
    page_count: int | None
    chunk_count: int
    uploaded_by: str
    created_at: datetime


class DocumentUploadOut(BaseModel):
    document: DocumentOut
    created: bool


class ChunkOut(ORM):
    id: str
    chunk_index: int
    section: str | None
    page: int | None
    text: str


class DocumentDetailOut(DocumentOut):
    chunks: list[ChunkOut]


class EvidenceOut(ORM):
    id: str
    label: str
    rank: int
    document_id: str
    chunk_id: str
    document_title: str
    document_type: str
    section: str | None
    page: int | None
    score: float
    excerpt: str


class AnswerOut(ORM):
    id: str
    question_id: str
    answer_text: str
    status: str
    confidence: float
    confidence_band: str
    confidence_breakdown: dict[str, Any]
    controls: list[str]
    engine: str
    insufficient_evidence: bool
    reviewer_notes: str | None
    last_edited_by: str
    reviewed_by: str | None
    reviewed_at: datetime | None
    version: int
    updated_at: datetime
    evidence: list[EvidenceOut]


class QuestionOut(ORM):
    id: str
    position: int
    external_ref: str | None
    section: str | None
    text: str
    answer: AnswerOut | None


class QuestionnaireSummaryOut(ORM):
    id: str
    name: str
    customer: str | None
    source_filename: str
    status: str
    uploaded_by: str
    created_at: datetime
    question_count: int
    answered_count: int
    approved_count: int


class QuestionnaireDetailOut(QuestionnaireSummaryOut):
    questions: list[QuestionOut]


class GenerateRequest(BaseModel):
    regenerate: bool = Field(
        default=False, description="Re-draft answers that are draft, rejected or needs_changes"
    )


class GenerateOut(BaseModel):
    questionnaire_id: str
    generated: int
    skipped_locked: int
    insufficient: int
    engine: str


class AnswerEdit(BaseModel):
    answer_text: str = Field(min_length=1, max_length=8000)


class TransitionRequest(BaseModel):
    to_status: Literal["draft", "in_review", "approved", "rejected", "needs_changes"]
    note: str | None = Field(default=None, max_length=4000)


class BulkTransitionRequest(TransitionRequest):
    answer_ids: list[str] | None = Field(default=None, description="Defaults to every eligible answer")


class BulkTransitionOut(BaseModel):
    updated: list[str]
    skipped: dict[str, str]


class AuditEventOut(ORM):
    id: str
    entity_type: str
    entity_id: str
    action: str
    from_status: str | None
    to_status: str | None
    actor: str
    note: str | None
    details: dict[str, Any]
    created_at: datetime


class ControlOut(BaseModel):
    id: str
    name: str
    domain: str
    soc2: list[str]
    iso27001: list[str]
    keywords: list[str]


class MeOut(BaseModel):
    subject: str
    role: str


class EngineInfo(BaseModel):
    provider: str
    llm_enabled: bool
    model: str | None
    company_name: str
