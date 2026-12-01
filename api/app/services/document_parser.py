"""Extract text from compliance documents and split it into retrievable, citable chunks.

Chunking uses LangChain's RecursiveCharacterTextSplitter, applied per markdown section (or per
PDF page) so every chunk keeps a precise citation anchor: section heading and/or page number.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass

from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


class DocumentParseError(ValueError):
    pass


@dataclass(frozen=True)
class Segment:
    text: str
    section: str | None
    page: int | None


@dataclass(frozen=True)
class Chunk:
    index: int
    text: str
    section: str | None
    page: int | None


@dataclass(frozen=True)
class ParsedDocument:
    title: str | None
    page_count: int | None
    chunks: list[Chunk]


def _markdown_segments(text: str) -> tuple[str | None, list[Segment]]:
    title: str | None = None
    trail: list[str] = []
    segments: list[Segment] = []
    buf: list[str] = []

    def flush() -> None:
        body = "\n".join(buf).strip()
        if body:
            segments.append(Segment(text=body, section=" > ".join(trail) or None, page=None))
        buf.clear()

    for line in text.splitlines():
        m = _HEADING.match(line)
        if m:
            flush()
            level, heading = len(m.group(1)), m.group(2).strip()
            if level == 1 and title is None:
                title = heading
            trail[:] = trail[: level - 1] + [heading]
            continue
        buf.append(line)
    flush()
    return title, segments


def _pdf_segments(content: bytes) -> tuple[str | None, int, list[Segment]]:
    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted:
            raise DocumentParseError("Encrypted PDFs are not supported")
        segments = []
        for i, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                segments.append(Segment(text=text, section=None, page=i))
        meta_title = None
        if reader.metadata and reader.metadata.title:
            meta_title = str(reader.metadata.title)
        return meta_title, len(reader.pages), segments
    except DocumentParseError:
        raise
    except Exception as exc:
        raise DocumentParseError("Unreadable PDF") from exc


def parse_document(
    content: bytes, extension: str, chunk_size: int = 900, overlap: int = 120
) -> ParsedDocument:
    page_count: int | None = None
    if extension == ".pdf":
        title, page_count, segments = _pdf_segments(content)
    else:
        text = content.decode("utf-8-sig")
        if extension in {".md", ".markdown"}:
            title, segments = _markdown_segments(text)
        else:
            title, segments = None, [Segment(text=text.strip(), section=None, page=None)]
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size, chunk_overlap=overlap, separators=["\n\n", "\n", ". ", " ", ""]
    )
    chunks: list[Chunk] = []
    for seg in segments:
        for piece in splitter.split_text(seg.text):
            piece = piece.strip()
            if len(piece) < 20:
                continue
            chunks.append(Chunk(index=len(chunks), text=piece, section=seg.section, page=seg.page))
    if not chunks:
        raise DocumentParseError("No extractable text found in document")
    return ParsedDocument(title=title, page_count=page_count, chunks=chunks)
