"""Upload validation: size limits, extension allow-lists, content sniffing and filename hygiene.

Uploaded bytes are parsed in memory and never written to disk under a user supplied name,
which removes the path traversal class of bugs entirely.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass

from fastapi import HTTPException, UploadFile, status

QUESTIONNAIRE_EXTENSIONS = {".csv", ".xlsx", ".json"}
DOCUMENT_EXTENSIONS = {".md", ".markdown", ".txt", ".pdf"}

_SAFE_CHARS = re.compile(r"[^A-Za-z0-9._ -]+")


@dataclass(frozen=True)
class ValidatedUpload:
    filename: str
    extension: str
    content: bytes
    sha256: str
    content_type: str


def sanitize_filename(raw: str | None) -> str:
    name = unicodedata.normalize("NFKC", raw or "upload")
    name = name.replace("\\", "/").split("/")[-1]  # drop any directory components
    name = _SAFE_CHARS.sub("_", name).strip(" .")
    name = re.sub(r"\.{2,}", ".", name)
    return (name or "upload")[:200]


def _extension(filename: str) -> str:
    dot = filename.rfind(".")
    return filename[dot:].lower() if dot != -1 else ""


def _sniff_ok(ext: str, content: bytes) -> bool:
    if ext == ".pdf":
        return content.startswith(b"%PDF-")
    if ext == ".xlsx":
        return content.startswith(b"PK\x03\x04")
    # Text formats: must decode as UTF-8 and contain no NUL bytes.
    if b"\x00" in content:
        return False
    try:
        content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return False
    return True


async def read_validated(file: UploadFile, allowed: set[str], max_bytes: int) -> ValidatedUpload:
    filename = sanitize_filename(file.filename)
    ext = _extension(filename)
    if ext not in allowed:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported file type '{ext or 'none'}'. Allowed: {', '.join(sorted(allowed))}",
        )
    buf = bytearray()
    while True:
        chunk = await file.read(64 * 1024)
        if not chunk:
            break
        buf.extend(chunk)
        if len(buf) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"File exceeds the {max_bytes // (1024 * 1024)} MB limit",
            )
    content = bytes(buf)
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File is empty")
    if not _sniff_ok(ext, content):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content does not match its extension",
        )
    return ValidatedUpload(
        filename=filename,
        extension=ext,
        content=content,
        sha256=hashlib.sha256(content).hexdigest(),
        content_type=(file.content_type or "application/octet-stream")[:100],
    )
