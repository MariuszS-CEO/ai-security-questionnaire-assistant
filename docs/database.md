# Database schema

PostgreSQL is the system of record (SQLite is supported for local development and the test suite).
The schema is managed with Alembic: `api/alembic/versions/0001_initial_schema.py`. CI runs
`alembic upgrade head`, `alembic check` (ORM models and migrations must match) and
`alembic downgrade base` against PostgreSQL on every push.

Primary keys are UUID strings. All timestamps are timezone-aware (UTC).

```mermaid
erDiagram
    documents ||--o{ document_chunks : "split into"
    questionnaires ||--o{ questions : contains
    questions ||--o| answers : "answered by"
    answers ||--o{ evidence_references : cites
    documents ||--o{ evidence_references : "cited in"
    document_chunks ||--o{ evidence_references : "anchors"

    documents {
        string id PK
        string title
        string filename "sanitised"
        string doc_type "policy | soc2_report | iso27001 | other"
        string content_type
        string sha256 "dedupe + integrity"
        int size_bytes
        int page_count "PDF only"
        int chunk_count
        string uploaded_by
        timestamptz created_at
    }
    document_chunks {
        string id PK
        string document_id FK
        int chunk_index "unique per document"
        string section "markdown heading trail"
        int page "PDF page"
        text text
        int token_count
    }
    questionnaires {
        string id PK
        string name
        string customer
        string source_filename
        string status "uploaded | answered | in_review | completed"
        string uploaded_by
        timestamptz created_at
        timestamptz updated_at
    }
    questions {
        string id PK
        string questionnaire_id FK
        int position "unique per questionnaire"
        string external_ref "customer's question id"
        string section
        text text
    }
    answers {
        string id PK
        string question_id FK "unique"
        text answer_text
        string status "draft | in_review | approved | rejected | needs_changes"
        float confidence
        string confidence_band
        json confidence_breakdown
        json controls "catalog ids"
        string engine
        bool insufficient_evidence
        text reviewer_notes
        string last_edited_by
        string reviewed_by
        timestamptz reviewed_at
        int version
        timestamptz created_at
        timestamptz updated_at
    }
    evidence_references {
        string id PK
        string answer_id FK
        string document_id FK
        string chunk_id FK
        string label "E1, E2 ... as cited in the answer"
        int rank
        float score "retrieval score"
        string section
        int page
        text excerpt
    }
    audit_events {
        string id PK
        string entity_type "document | questionnaire | answer"
        string entity_id
        string action
        string from_status
        string to_status
        string actor
        text note
        json details
        timestamptz created_at
    }
```

## Notes

* **Integrity of citations.** Evidence references point at the exact chunk and also store the
  excerpt, so an exported answer remains reproducible even if the source document is later
  replaced. Deleting a document that is cited by an approved answer is refused (409).
* **Audit log** is append-only from the application's point of view (no update/delete code
  paths). In production, grant the API role `INSERT, SELECT` only on `audit_events`.
* **Indexes** cover the common access paths: chunks by document, questions by questionnaire,
  answers by question (unique) and status, evidence by answer and document, audit by entity and time.
* **Multi-tenancy** is out of scope for this version; the recommended path is a `tenant_id` column on
  every table plus PostgreSQL row-level security.
