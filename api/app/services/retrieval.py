"""Evidence retrieval implemented as a LangChain retriever.

``ComplianceRetriever`` is a ``langchain_core`` ``BaseRetriever`` backed by an in-process
Okapi BM25 index built from the chunks stored in PostgreSQL. It is deterministic, needs no
embedding API, and returns LangChain ``Document`` objects whose metadata carries everything
needed for a citation (document id, chunk id, section, page, score). It can be swapped for a
pgvector or hybrid retriever without touching the rest of the pipeline.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any

from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from pydantic import ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Document as DocumentRow
from app.models import DocumentChunk
from app.services.text import tokenize


@dataclass
class IndexedChunk:
    chunk_id: str
    document_id: str
    doc_title: str
    doc_type: str
    section: str | None
    page: int | None
    text: str
    tf: Counter[str] = field(default_factory=Counter)
    length: int = 0


class BM25Index:
    def __init__(self, chunks: list[IndexedChunk], k1: float = 1.4, b: float = 0.72) -> None:
        self.k1, self.b = k1, b
        self.chunks = chunks
        df: Counter[str] = Counter()
        for c in chunks:
            # Section headings are part of the searchable text: they are strong topical signals.
            toks = tokenize(f"{c.section or ''} {c.text}")
            c.tf = Counter(toks)
            c.length = len(toks)
            df.update(set(toks))
        self.n = len(chunks)
        self.avgdl = (sum(c.length for c in chunks) / self.n) if self.n else 0.0
        self.idf = {t: math.log(1 + (self.n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.max_idf = math.log(1 + (self.n + 0.5) / 0.5) if self.n else 1.0

    def term_idf(self, term: str) -> float:
        """IDF of a term; terms absent from the corpus get the maximum IDF (they are the most
        informative and, being absent, cannot be covered by any evidence)."""
        return self.idf.get(term, self.max_idf)

    def in_corpus(self, term: str) -> bool:
        return term in self.idf

    def score(self, query_tokens: list[str]) -> list[tuple[IndexedChunk, float]]:
        if not self.n:
            return []
        q = Counter(query_tokens)
        results = []
        for c in self.chunks:
            s = 0.0
            for term, qf in q.items():
                f = c.tf.get(term)
                if not f:
                    continue
                idf = self.idf.get(term, 0.0)
                denom = f + self.k1 * (1 - self.b + self.b * c.length / (self.avgdl or 1))
                s += idf * (f * (self.k1 + 1)) / denom * (1 + 0.25 * (qf - 1))
            if s > 0:
                results.append((c, s))
        results.sort(key=lambda r: (-r[1], r[0].chunk_id))
        return results


def build_index(db: Session) -> BM25Index:
    rows = db.execute(
        select(DocumentChunk, DocumentRow.title, DocumentRow.doc_type).join(
            DocumentRow, DocumentRow.id == DocumentChunk.document_id
        )
    ).all()
    chunks = [
        IndexedChunk(
            chunk_id=ch.id,
            document_id=ch.document_id,
            doc_title=title,
            doc_type=doc_type,
            section=ch.section,
            page=ch.page,
            text=ch.text,
        )
        for ch, title, doc_type in rows
    ]
    chunks.sort(key=lambda c: (c.document_id, c.chunk_id))
    return BM25Index(chunks)


class ComplianceRetriever(BaseRetriever):
    """BM25 retriever over compliance documentation with per-document diversity."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    index: Any
    k: int = 5
    max_per_document: int = 2
    min_score: float = 0.5

    def _get_relevant_documents(
        self, query: str, *, run_manager: CallbackManagerForRetrieverRun
    ) -> list[Document]:
        ranked = self.index.score(tokenize(query, expand=True))
        per_doc: dict[str, int] = defaultdict(int)
        docs: list[Document] = []
        for chunk, score in ranked:
            if score < self.min_score or per_doc[chunk.document_id] >= self.max_per_document:
                continue
            per_doc[chunk.document_id] += 1
            docs.append(
                Document(
                    page_content=chunk.text,
                    metadata={
                        "chunk_id": chunk.chunk_id,
                        "document_id": chunk.document_id,
                        "doc_title": chunk.doc_title,
                        "doc_type": chunk.doc_type,
                        "section": chunk.section,
                        "page": chunk.page,
                        "score": round(score, 4),
                    },
                )
            )
            if len(docs) >= self.k:
                break
        return docs
