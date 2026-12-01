"""Persist uploaded documents and questionnaires."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Document, DocumentChunk, Question, Questionnaire
from app.services import audit
from app.services.document_parser import parse_document
from app.services.questionnaire_parser import parse_questionnaire
from app.services.text import tokenize
from app.services.uploads import ValidatedUpload


def ingest_document(
    db: Session, upload: ValidatedUpload, doc_type: str, title: str | None, actor: str, settings: Settings
) -> tuple[Document, bool]:
    """Returns (document, created). Identical content of the same type is de-duplicated by hash."""
    existing = db.scalar(
        select(Document).where(Document.sha256 == upload.sha256, Document.doc_type == doc_type)
    )
    if existing:
        return existing, False
    parsed = parse_document(upload.content, upload.extension, settings.chunk_size, settings.chunk_overlap)
    doc = Document(
        title=(title or parsed.title or upload.filename)[:255],
        filename=upload.filename,
        doc_type=doc_type,
        content_type=upload.content_type,
        sha256=upload.sha256,
        size_bytes=len(upload.content),
        page_count=parsed.page_count,
        chunk_count=len(parsed.chunks),
        uploaded_by=actor,
    )
    doc.chunks = [
        DocumentChunk(
            chunk_index=c.index,
            section=(c.section or None) and c.section[:255],
            page=c.page,
            text=c.text,
            token_count=len(tokenize(c.text)),
        )
        for c in parsed.chunks
    ]
    db.add(doc)
    db.flush()
    audit.record(
        db,
        entity_type="document",
        entity_id=doc.id,
        action="document.uploaded",
        actor=actor,
        details={"doc_type": doc_type, "chunks": doc.chunk_count, "sha256": doc.sha256},
    )
    db.commit()
    return doc, True


def ingest_questionnaire(
    db: Session,
    upload: ValidatedUpload,
    name: str | None,
    customer: str | None,
    actor: str,
    settings: Settings,
) -> Questionnaire:
    parsed = parse_questionnaire(upload.content, upload.extension, settings.max_questions_per_questionnaire)
    qn = Questionnaire(
        name=(name or upload.filename.rsplit(".", 1)[0])[:255],
        customer=customer[:255] if customer else None,
        source_filename=upload.filename,
        uploaded_by=actor,
    )
    qn.questions = [
        Question(position=p.position, external_ref=p.external_ref, section=p.section, text=p.text)
        for p in parsed
    ]
    db.add(qn)
    db.flush()
    audit.record(
        db,
        entity_type="questionnaire",
        entity_id=qn.id,
        action="questionnaire.uploaded",
        actor=actor,
        details={"questions": len(parsed), "filename": upload.filename},
    )
    db.commit()
    return qn
