# Security controls of this product

The assistant processes a company's most sensitive assurance material, so it is built to the same
bar it helps customers evidence. This document lists the controls implemented in the code and the
ones a deployment must add.

## Implemented

| Area | Control | Where |
| --- | --- | --- |
| Authentication | Bearer tokens configured as `role:token` pairs; only SHA-256 fingerprints kept in memory; constant-time comparison; tokens shorter than 12 characters rejected; API refuses to start in `production` without tokens | `app/core/security.py`, `app/main.py` |
| Authorization | Hierarchical RBAC (viewer, editor, reviewer, admin) enforced per endpoint and per workflow transition | `app/api/routes.py`, `app/services/workflow.py` |
| Separation of duties | The last editor of an answer cannot approve it (configurable, on by default) | `workflow.py` |
| No rubber-stamping of gaps | An answer generated without supporting evidence cannot be approved until a person has rewritten or edited it | `workflow.py` |
| Human approval before release | Final Excel export refused (409) until every answer is approved; draft exports are visibly labelled | `routes.py`, `export.py` |
| Audit trail | Uploads, deletions, generation, edits, every status change and every export are recorded with actor, from/to status, note and timestamp | `app/services/audit.py` |
| Upload hardening | Extension allow-lists, streaming size limit (`MAX_UPLOAD_MB`), magic-byte sniffing for PDF/XLSX, UTF-8 and NUL checks for text, encrypted PDFs rejected, question count limit | `app/services/uploads.py`, parsers |
| No path traversal | Uploaded bytes are parsed in memory and never written to disk under a user-controlled name; stored filenames are normalised and stripped of directory components | `uploads.py` |
| Spreadsheet formula injection | Every exported cell that starts with `= + - @ TAB CR` is prefixed with `'` | `export.py` |
| Output integrity | The local engine is extractive (quotes evidence verbatim). LLM citations are validated against supplied evidence; uncited LLM answers are downgraded to insufficient evidence | `engines.py` |
| Prompt injection | Evidence is fenced and declared untrusted in the system prompt; fence markers inside documents are removed | `prompts.py` |
| Secret handling | Secrets are `SecretStr` (never printed in settings reprs); JSON logs pass through a redaction filter for bearer tokens, `api_key=`/`token=`/`password=` pairs and `sk-` style keys; query strings are not logged; `.env` is git-ignored | `app/core/config.py`, `app/core/logging.py` |
| HTTP hardening | `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`, `Permissions-Policy`; strict CSP on the web tier; explicit CORS allow-list; request ids | `app/main.py`, `web/nginx.conf` |
| Browser token storage | API token kept in `sessionStorage` (cleared when the tab closes), never in cookies or `localStorage` | `web/src/api.ts` |
| Containers | Non-root users, read-only API root filesystem, `no-new-privileges`, database not published to the host | Dockerfiles, `docker-compose.yml` |
| Data minimisation | The default engine makes no outbound calls; with an LLM configured only the question and the top-k excerpts are sent | `engines.py` |
| Supply chain | Lockfile for the web app, Dependabot for pip/npm/actions/docker, `npm audit` and `pip-audit` in CI, least-privilege workflow permissions | `.github/` |

## Required for production (not provided here)

* Replace static tokens with OIDC/SAML SSO and short-lived sessions (the `resolve_principal`
  function is the single integration point).
* TLS everywhere, managed PostgreSQL with encryption at rest, backups and PITR.
* Secrets from a secret manager rather than environment files.
* Rate limiting at the edge (per token and per IP) and a WAF.
* Malware scanning of uploads if documents come from outside the security team.
* Tenant isolation (`tenant_id` + row-level security) before serving multiple organisations.
* A data processing review before enabling a hosted LLM provider, or use a self-hosted
  OpenAI-compatible model.

## Reporting a vulnerability

Please open a private security advisory on the GitHub repository rather than a public issue.
