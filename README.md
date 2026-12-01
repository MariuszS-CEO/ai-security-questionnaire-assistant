# AI Security Questionnaire Assistant

Answer customer security questionnaires automatically, **from your own compliance evidence**, with
citations, explainable confidence scores and a reviewer sign-off before anything leaves the building.

Upload the questionnaire a customer sent you (CSV, Excel or JSON), upload your policies, SOC 2
report and ISO 27001 documentation, and the assistant maps every question to SOC 2 / ISO 27001
controls, retrieves the supporting evidence, drafts an answer, scores how well the evidence supports
it and hands it to a reviewer. Approved questionnaires export to Excel, ready to send back.

```
Upload questionnaire -> AI maps controls -> Generates answers -> References evidence -> Produces completed questionnaire
```

[![CI](https://github.com/switamariusz-engineerandAIresearch/ai-security-questionnaire-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/switamariusz-engineerandAIresearch/ai-security-questionnaire-assistant/actions/workflows/ci.yml)

## Features

| # | Feature | How |
| --- | --- | --- |
| 1 | Upload security questionnaires | CSV, XLSX, JSON; question / id / section columns detected from headers |
| 2 | Upload company policies | Markdown, text, PDF; split per section or page so citations are precise |
| 3 | Upload SOC 2 reports | Same pipeline, typed `soc2_report` |
| 4 | Upload ISO 27001 documentation | Same pipeline, typed `iso27001` (scope statements, SoA, procedures) |
| 5 | AI-powered answer generation | LangChain retriever + answer engine: deterministic extractive engine by default, any OpenAI-compatible chat model optionally |
| 6 | Confidence scoring | Retrieval strength, evidence coverage, control match and corroboration, with a written explanation |
| 7 | Evidence references | Document, section or page, retrieval score and the exact excerpt for every citation; "insufficient evidence" when nothing supports an answer |
| 8 | Reviewer workflow | draft, in review, needs changes, rejected, approved; reviewer notes; separation of duties; full audit trail |
| 9 | Export to Excel | Summary, completed questionnaire and evidence sheets; final export only after approval |
| 10 | Executive dashboard | Status mix, confidence distribution, SOC 2 / ISO 27001 coverage and gaps, items needing attention |

## Architecture

```mermaid
flowchart LR
    B[Browser] --> W[web: React + Vite on nginx]
    W -->|/api/v1| A[api: FastAPI + LangChain]
    A --> P[(PostgreSQL)]
    A -.optional.-> L[OpenAI-compatible LLM]
```

Inside the API, a question flows through **control mapping** (unified catalog of 24 controls mapped
to SOC 2 TSC and ISO/IEC 27001:2022), **retrieval** (a LangChain `BaseRetriever` running BM25 over
chunked documents), an **answer engine**, **confidence scoring** and **persistence** of the answer,
its evidence references and an audit event.

Full details: [docs/architecture.md](docs/architecture.md) · [docs/database.md](docs/database.md) ·
[docs/api.md](docs/api.md) · [docs/prompts.md](docs/prompts.md) · [docs/security.md](docs/security.md)

### Repository layout

```
api/                    FastAPI service
  app/
    api/                HTTP routes, serializers
    core/               config, database, auth/RBAC, logging
    services/           parsing, ingestion, controls, retrieval, engines, confidence,
                        workflow, export, dashboard, audit
    data/               control catalog (SOC 2 + ISO 27001 mappings)
    cli.py              load-sample / demo commands
  alembic/              database migrations
  tests/                pytest suite (unit + end-to-end API)
web/                    React + TypeScript console (Vite), nginx config
sample_data/            fictional sample company: policies, SOC 2 excerpt, ISO 27001 docs, questionnaire
docs/                   architecture, database, API, prompts, security
.github/                CI, release workflow, Dependabot
docker-compose.yml      postgres + api + web
```

## Quick start with Docker Compose

```bash
cp .env.example .env          # set your own tokens and database password
docker compose up --build
docker compose exec api python -m app.cli load-sample --generate
```

* Web console: http://localhost:8080 (sign in with one of the tokens from `ASQA_API_TOKENS`)
* API docs: http://localhost:8000/docs

Without a `.env`, Compose starts with clearly named local-only tokens such as
`local-editor-token-change-me` and `local-reviewer-token-change-me`. Change them before exposing the
stack anywhere.

## Run without Docker

Requirements: Python 3.11+ and Node.js 20.19+ (22 recommended).

```bash
# API (SQLite by default; set DATABASE_URL for PostgreSQL)
cd api
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
export ASQA_API_TOKENS="admin:dev-admin-token-123,reviewer:dev-reviewer-token-123,editor:dev-editor-token-123"
export COMPANY_NAME="Brightpath Cloud (sample)"
alembic upgrade head
python -m app.cli load-sample --generate
uvicorn app.main:app --reload --port 8000

# Web console (new terminal)
cd web
npm ci
npm run dev        # http://localhost:5173, proxies /api to :8000
```

PostgreSQL example: `DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/asqa`.

## The sample dataset

`sample_data/` contains a **fictional** SaaS company, *Brightpath Cloud*, and a fictional customer,
*Example Retail Co.*: 12 policies and standards, an excerpt shaped like a SOC 2 Type II report, an
ISMS scope statement and a Statement of Applicability excerpt, plus a 30-question customer
questionnaire in CSV, XLSX and JSON. None of it is a real report, certificate or organisation.
Three questions (FedRAMP, bring-your-own-key, bug bounty) are intentionally not covered by the
documents to show how gaps are reported.

```bash
cd api
python -m app.cli demo --out sample_questionnaire_draft.xlsx
```

prints every generated answer with its confidence and evidence, and writes a draft workbook.
Excerpt of real output with the local engine:

```
[IAM-1] Is multi-factor authentication enforced for all workforce access to production systems?
  -> (0.86 high) Yes. Multi-factor authentication is enforced for all workforce access to corporate
     applications, the cloud provider console and production systems [E1]. Control: Multi-factor
     authentication is enforced for all workforce access to production systems via the corporate
     identity provider [E2].
  evidence: E1 Access Control Policy > Authentication; E2 SOC 2 excerpt > CC6.1 Logical access

[BCP-1] What are your recovery time objective (RTO) and recovery point objective (RPO) for the production service?
  -> (0.85 high) The production service has a recovery time objective (RTO) of 4 hours and a
     recovery point objective (RPO) of 1 hour [E1].

[GAP-1] Do you hold a FedRAMP authorization?
  -> (0.10 low) Insufficient evidence: no supporting statement was found in the uploaded policies,
     SOC 2 or ISO 27001 documentation. This answer needs input from the security team before it
     can be submitted.
```

## Answer engines: local vs OpenAI-compatible

| | Local (default) | OpenAI-compatible |
| --- | --- | --- |
| Enable | `LLM_PROVIDER=local` | `LLM_PROVIDER=openai_compatible`, `LLM_API_KEY` (or `OPENAI_API_KEY`), `LLM_MODEL`, optional `LLM_BASE_URL` |
| Network | No outbound calls | Question + top-k excerpts sent to the configured endpoint |
| Style | Extractive: quotes complete evidence sentences with citations | Fluent first-person answers with citations |
| Guardrails | Refuses when key concepts are absent from the documentation; multi-part questions answered per part | JSON output, citation validation, uncited answers downgraded, automatic fallback to local |
| Use when | Demos, tests, air-gapped or highly regulated deployments | Customer-facing polish, with a provider or self-hosted model you trust |

Both engines share the same retrieval, control mapping, confidence scoring, workflow and export.
If the provider is set but the key or model is missing, the API stays on the local engine. The active
engine is visible in the UI header and at `GET /api/v1/engine`.

## API overview

All endpoints live under `/api/v1` and need `Authorization: Bearer <token>`.

| Area | Endpoints |
| --- | --- |
| Evidence | `POST /documents`, `GET /documents`, `GET /documents/{id}`, `DELETE /documents/{id}` |
| Questionnaires | `POST /questionnaires`, `GET /questionnaires`, `GET /questionnaires/{id}`, `POST /questionnaires/{id}/generate` |
| Review | `PATCH /answers/{id}`, `POST /answers/{id}/transition`, `POST /questionnaires/{id}/transition` (bulk), `GET /answers/{id}/audit`, `GET /questionnaires/{id}/audit` |
| Export | `GET /questionnaires/{id}/export?mode=draft\|final` |
| Dashboard and meta | `GET /dashboard`, `GET /controls`, `GET /engine`, `GET /me`, `GET /health` |

See [docs/api.md](docs/api.md) for roles, request examples and error codes.

## Roles

| Role | Can |
| --- | --- |
| viewer | read everything, download exports |
| editor | upload documents and questionnaires, generate and edit answers, submit for review |
| reviewer | everything an editor can, plus approve, reject, request changes, reopen |
| admin | everything, plus delete documents |

## Security notes

* Authentication by bearer tokens with RBAC; replace with your SSO provider for production
  (single integration point in `app/core/security.py`).
* Upload allow-lists, size limits, content sniffing; files are parsed in memory and never written
  under user-supplied names.
* Answers cite only evidence that was actually retrieved; unsupported questions are flagged, not
  guessed.
* Final exports require reviewer approval of every answer; separation of duties stops self-approval,
  and answers without evidence must be completed by a person before they can be approved.
* Every upload, generation, edit, status change, export and deletion is audited.
* Secrets are never logged; spreadsheet exports are protected against formula injection; the web
  tier ships a strict Content Security Policy.

Full list and production checklist: [docs/security.md](docs/security.md).

## Development

```bash
make install     # API + web dependencies
make lint        # ruff, ruff format --check, mypy
make test        # pytest + web production build
make demo        # sample dataset end to end
```

CI (`.github/workflows/ci.yml`) runs lint, type checks and tests on SQLite and PostgreSQL,
verifies migrations match the models, runs the no-API-key demo and uploads the draft workbook as an
artifact, builds the web app, audits dependencies and builds both Docker images. No secrets are
required. Pushing a `vX.Y.Z` tag publishes images to GitHub Container Registry.

## Roadmap

* SSO (OIDC/SAML) and multi-tenant workspaces with row-level security
* Hybrid retrieval with pgvector embeddings alongside BM25
* Background job queue for very large questionnaires
* Answer library: reuse previously approved answers across questionnaires
* Additional frameworks (HIPAA, PCI DSS, NIST CSF) in the control catalog
* Import and export of vendor portal formats (SIG, CAIQ)

## License

MIT, see [LICENSE](LICENSE).
