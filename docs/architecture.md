# Architecture

## Goals

1. Answer customer security questionnaires **only** from the company's own evidence (policies, SOC 2
   reports, ISO 27001 documentation).
2. Make every answer **traceable** (evidence references down to section/page and excerpt) and
   **explainable** (confidence built from observable signals).
3. Keep a human in the loop: nothing is exported as final until a reviewer approves it.
4. Run fully offline by default; plug in any OpenAI-compatible model when the customer allows it.

## System context

```mermaid
flowchart LR
    U[Security / sales engineer] -->|browser| W[Web console<br/>React + Vite, served by nginx]
    R[Reviewer] -->|browser| W
    W -->|/api/v1 JSON + multipart<br/>Bearer token| A[API service<br/>FastAPI + LangChain]
    A -->|SQLAlchemy / psycopg| P[(PostgreSQL)]
    A -.->|optional, HTTPS<br/>OpenAI-compatible chat API| L[LLM endpoint<br/>hosted or self-hosted]
    CI[GitHub Actions] -->|lint, tests, builds, images| GHCR[(Container registry)]
```

## Containers

| Container | Tech | Responsibility |
| --- | --- | --- |
| `web` | React 19, TypeScript, Vite, nginx (unprivileged) | Upload UI, review workspace, dashboard, Excel download. Proxies `/api` to the API and sets CSP and other security headers. |
| `api` | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, LangChain, openpyxl, pypdf | Parsing, chunking, control mapping, retrieval, answer generation, scoring, workflow, export, audit. Stateless; scale horizontally. |
| `db` | PostgreSQL 16 | System of record: documents and chunks, questionnaires, answers, evidence references, audit log. |

## API service internals

```mermaid
flowchart TB
    subgraph HTTP layer
      R1[routes.py<br/>RBAC dependencies] --> S1
    end
    subgraph Services
      S1[uploads.py<br/>size/type/sniffing] --> S2[questionnaire_parser.py<br/>CSV / XLSX / JSON]
      S1 --> S3[document_parser.py<br/>MD / TXT / PDF + LangChain splitter]
      S2 & S3 --> S4[ingestion.py]
      S5[answering.py<br/>pipeline] --> S6[controls.py<br/>catalog mapping]
      S5 --> S7[retrieval.py<br/>LangChain BaseRetriever, BM25]
      S5 --> S8[engines.py<br/>local extractive / LLM chain]
      S5 --> S9[confidence.py]
      S10[workflow.py<br/>state machine + SoD]
      S11[export.py<br/>openpyxl]
      S12[dashboard.py]
      S13[audit.py]
    end
    S4 & S5 & S10 & S11 --> S13
    S4 & S5 & S10 & S11 & S12 --> DB[(PostgreSQL)]
```

## The answering pipeline

`Upload questionnaire -> AI maps controls -> Generates answers -> References evidence -> Produces completed questionnaire`

```mermaid
sequenceDiagram
    participant UI as Web console
    participant API as FastAPI
    participant CM as Control mapper
    participant RT as ComplianceRetriever
    participant EN as Answer engine
    participant CS as Confidence scorer
    participant DB as PostgreSQL

    UI->>API: POST /questionnaires (CSV/XLSX/JSON)
    API->>DB: questionnaire + questions
    UI->>API: POST /questionnaires/{id}/generate
    API->>DB: load all document chunks
    API->>RT: build BM25 index (LangChain retriever)
    loop every unlocked question
        API->>CM: map question -> controls (SOC 2 TSC + ISO 27001 Annex A)
        API->>RT: invoke(question + section + top control name)
        RT-->>API: top-k Documents (max 2 per source document)
        API->>EN: question, controls, labelled evidence [E1..Ek]
        EN-->>API: answer text, citations, insufficient_evidence flag
        API->>CS: cited evidence, controls, flags
        CS-->>API: score, band, components, explanation
        API->>DB: answer (draft) + evidence references + audit event
    end
    UI->>API: review transitions / edits
    UI->>API: GET /questionnaires/{id}/export?mode=final
    API-->>UI: completed .xlsx (only if every answer is approved)
```

### 1. Control mapping

`app/data/control_catalog.json` is a unified control catalog of 24 controls (governance, IAM,
cryptography, logging, incident response, resilience, vulnerability management, SDLC, vendors,
people, data protection, infrastructure, assurance). Each control lists SOC 2 Trust Services
Criteria, ISO/IEC 27001:2022 clauses or Annex A controls, and keywords. Mapping is deterministic
keyword-phrase scoring with longer phrases weighted higher; the top three controls are stored on
the answer. The mapping drives retrieval query expansion, confidence and framework coverage on the
dashboard.

### 2. Retrieval

`ComplianceRetriever` is a `langchain_core.retrievers.BaseRetriever`. It runs Okapi BM25 over
Snowball-stemmed tokens of every chunk (section headings included), expands common abbreviations
(MFA, SSO, DR, PII ...), and limits results to two chunks per source document so answers can be
corroborated across a policy, the SOC 2 report and the ISO documentation. Each returned LangChain
`Document` carries `document_id`, `chunk_id`, `section`, `page` and `score`, which become the
evidence reference.

Chunks are produced by LangChain's `RecursiveCharacterTextSplitter` **per markdown section or PDF
page**, so every chunk has a stable citation anchor.

> Scaling path: swap the in-process BM25 index for PostgreSQL full-text search or pgvector hybrid
> retrieval. Only `retrieval.py` changes; the retriever interface is the LangChain one.

### 3. Answer engines

| Engine | When | Behaviour |
| --- | --- | --- |
| `local-extractive-v1` | Default, and whenever no model is configured | Quotes complete sentences from the retrieved evidence, cites each one, handles multi-part questions, refuses when the question's key concepts are absent from the documentation. Cannot hallucinate. |
| `llm:<model>` | `LLM_PROVIDER=openai_compatible` with `LLM_API_KEY` and `LLM_MODEL` | LangChain chain `ChatPromptTemplate -> ChatOpenAI(base_url=...) -> JsonOutputParser`. Citations are re-validated against the evidence actually supplied; invented labels are stripped; an answer with no valid citation is marked insufficient. On any error it falls back to the local engine. |

See [prompts.md](prompts.md) for the full prompt.

### 4. Confidence scoring

See `app/services/confidence.py`. The score is a weighted sum of four components in [0, 1]:

| Component | Weight | Signal |
| --- | --- | --- |
| retrieval_strength | 0.35 | best cited BM25 score `s`, squashed as `s / (s + 8)` |
| evidence_coverage | 0.35 | IDF-weighted share of question terms present in the cited evidence |
| control_match | 0.15 | strength of the top control mapping |
| corroboration | 0.15 | distinct source documents cited (1 = 0.33, 3+ = 1.0) |

Caps: insufficient evidence -> max 0.25; partial match (question concepts absent from the
documentation) -> max 0.45. Bands: high >= 0.75, medium >= 0.5, low otherwise. The breakdown and a
plain-language explanation are stored with each answer and shown in the UI.

### 5. Reviewer workflow

```mermaid
stateDiagram-v2
    [*] --> draft: generated / edited
    draft --> in_review: editor submits
    needs_changes --> in_review: editor resubmits
    needs_changes --> draft
    in_review --> approved: reviewer
    in_review --> needs_changes: reviewer + note
    in_review --> rejected: reviewer + note
    in_review --> draft: editor withdraws
    rejected --> draft: editor
    approved --> needs_changes: reviewer reopens + note
```

* Editing is allowed only in `draft`, `needs_changes` and `rejected`; an edit bumps the version and
  returns the answer to `draft`.
* `approved` and `in_review` answers are locked: regeneration skips them.
* Separation of duties (on by default): the person who last edited an answer cannot approve it.
* Answers flagged "insufficient evidence" cannot be approved until a person has written or edited
  them, so gaps are never shipped as generated.
* Every transition, edit, generation, upload, export and deletion is written to `audit_events`.
* The questionnaire status is derived: `uploaded -> answered -> in_review -> completed`.

### 6. Export

`GET /questionnaires/{id}/export?mode=draft|final` produces an `.xlsx` with three sheets: Summary,
Questionnaire (ref, section, question, answer, status, confidence, band, controls, evidence) and
Evidence (document, type, section, page, score, excerpt). `final` returns 409 until every answer is
approved; drafts are clearly labelled. Cells are protected against formula injection.

### 7. Dashboard

`GET /dashboard` aggregates answers by status, a confidence histogram, low-confidence and
no-evidence items, SOC 2 / ISO 27001 coverage (requirements touched by questions vs requirements
backed by cited evidence, with the gap list), evidence library composition and per-questionnaire
progress.

## Deployment

* `docker compose up --build` runs the full stack locally.
* CI builds both images on every push; tagging `vX.Y.Z` publishes them to GHCR.
* Production checklist: managed PostgreSQL with encryption and backups, TLS termination in front of
  `web`, OIDC/SAML in place of static tokens, secrets from a secret manager, several API replicas,
  and a background worker for very large questionnaires (see Roadmap in the README).
