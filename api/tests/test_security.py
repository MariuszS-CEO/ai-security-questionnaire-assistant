import logging

import pytest
from fastapi import HTTPException

from app.core.logging import JsonFormatter, redact
from app.services.export import safe_cell
from app.services.uploads import sanitize_filename

from .conftest import EDITOR, VIEWER


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("../../etc/passwd", "passwd"),
        ("..\\..\\windows\\system.ini", "system.ini"),
        ("policy<script>.md", "policy_script_.md"),
        ("...", "upload"),
        (None, "upload"),
    ],
)
def test_sanitize_filename(raw, expected):
    assert sanitize_filename(raw) == expected


def test_auth_required(client):
    assert client.get("/api/v1/documents").status_code == 401
    assert (
        client.get("/api/v1/documents", headers={"Authorization": "Bearer wrong-token-123"}).status_code
        == 401
    )
    assert client.get("/api/v1/documents", headers=VIEWER).status_code == 200
    assert client.get("/health").status_code == 200


def test_viewer_cannot_upload(client):
    r = client.post(
        "/api/v1/documents",
        headers=VIEWER,
        files={"file": ("a.md", b"# A\n\ntext text text text text")},
        data={"doc_type": "policy"},
    )
    assert r.status_code == 403


def test_upload_type_size_and_content_checks(client, monkeypatch):
    r = client.post(
        "/api/v1/documents",
        headers=EDITOR,
        files={"file": ("evil.exe", b"MZ....")},
        data={"doc_type": "policy"},
    )
    assert r.status_code == 415
    r = client.post(
        "/api/v1/documents",
        headers=EDITOR,
        files={"file": ("fake.pdf", b"not a pdf at all")},
        data={"doc_type": "policy"},
    )
    assert r.status_code == 400
    r = client.post(
        "/api/v1/documents",
        headers=EDITOR,
        files={"file": ("x.md", b"# A\n\nok")},
        data={"doc_type": "invalid"},
    )
    assert r.status_code == 422

    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "max_upload_mb", 0)
    r = client.post(
        "/api/v1/documents",
        headers=EDITOR,
        files={"file": ("big.md", b"# A\n\n" + b"x" * 2048)},
        data={"doc_type": "policy"},
    )
    assert r.status_code == 413


def test_security_headers(client):
    r = client.get("/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert "X-Request-ID" in r.headers


def test_formula_injection_neutralised():
    assert safe_cell('=HYPERLINK("http://x")') == '\'=HYPERLINK("http://x")'
    assert safe_cell("@SUM(A1)") == "'@SUM(A1)"
    assert safe_cell("Plain answer") == "Plain answer"
    assert safe_cell(0.5) == 0.5


def test_log_redaction():
    assert "abc123" not in redact("Authorization: Bearer abc123")
    assert "s3cr3t" not in redact("api_key=s3cr3t other")
    record = logging.LogRecord("t", logging.INFO, __file__, 1, "token=supersecretvalue", None, None)
    assert "supersecretvalue" not in JsonFormatter().format(record)


def test_bad_token_config_rejected():
    from app.core.security import _token_table

    with pytest.raises(ValueError):
        _token_table("superuser:abcdefghijklmnop")
    with pytest.raises(ValueError):
        _token_table("admin:short")


def test_read_validated_rejects_empty():
    import asyncio
    import io

    from fastapi import UploadFile

    from app.services.uploads import read_validated

    with pytest.raises(HTTPException) as exc:
        asyncio.run(read_validated(UploadFile(file=io.BytesIO(b""), filename="a.md"), {".md"}, 1024))
    assert exc.value.status_code == 400
