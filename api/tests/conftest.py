from __future__ import annotations

import os
import tempfile
from collections.abc import Iterator
from pathlib import Path

# Configure the app for tests before any app module is imported.
_DB_FILE = Path(tempfile.mkdtemp()) / "asqa-test.db"
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_DB_FILE}")
os.environ["ASQA_API_TOKENS"] = (
    "admin:test-admin-token-0001,reviewer:test-reviewer-token-01,"
    "editor:test-editor-token-0001,viewer:test-viewer-token-0001,reviewer:test-reviewer-token-02"
)
os.environ["LLM_PROVIDER"] = "local"
os.environ["COMPANY_NAME"] = "Brightpath Cloud (sample)"
os.environ["ENVIRONMENT"] = "test"

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from alembic import command  # noqa: E402

API_DIR = Path(__file__).resolve().parents[1]
SAMPLE_DIR = API_DIR.parent / "sample_data"

ADMIN = {"Authorization": "Bearer test-admin-token-0001"}
REVIEWER = {"Authorization": "Bearer test-reviewer-token-01"}
REVIEWER_2 = {"Authorization": "Bearer test-reviewer-token-02"}
EDITOR = {"Authorization": "Bearer test-editor-token-0001"}
VIEWER = {"Authorization": "Bearer test-viewer-token-0001"}


def _reset_schema() -> None:
    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_DIR / "alembic"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


@pytest.fixture()
def db_schema() -> Iterator[None]:
    _reset_schema()
    yield


@pytest.fixture()
def client(db_schema: None) -> Iterator[TestClient]:
    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture()
def db_session(db_schema: None):  # type: ignore[no-untyped-def]
    from app.core.db import SessionLocal

    with SessionLocal() as session:
        yield session


def upload_sample(client: TestClient) -> str:
    """Upload every sample document and the sample questionnaire through the API."""
    folders = {"policies": "policy", "soc2": "soc2_report", "iso27001": "iso27001"}
    for folder, doc_type in folders.items():
        for path in sorted((SAMPLE_DIR / folder).glob("*.md")):
            r = client.post(
                "/api/v1/documents",
                headers=EDITOR,
                files={"file": (path.name, path.read_bytes(), "text/markdown")},
                data={"doc_type": doc_type},
            )
            assert r.status_code == 201, r.text
    q = SAMPLE_DIR / "questionnaires" / "brightpath_customer_security_questionnaire.csv"
    r = client.post(
        "/api/v1/questionnaires",
        headers=EDITOR,
        files={"file": (q.name, q.read_bytes(), "text/csv")},
        data={"name": "Sample questionnaire", "customer": "Example Retail Co. (fictional)"},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]
