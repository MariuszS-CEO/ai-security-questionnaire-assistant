# API reference

FastAPI serves interactive documentation at `http://localhost:8000/docs` (Swagger UI) and
`/redoc`. The OpenAPI document is at `/openapi.json`.

All `/api/v1` endpoints require `Authorization: Bearer <token>`. Roles are hierarchical:
`viewer < editor < reviewer < admin`.

| Method | Path | Min role | Purpose |
| --- | --- | --- | --- |
| `GET` | `/health` | none | Liveness probe |
| `GET` | `/api/v1/me` | viewer | Who am I, which role |
| `GET` | `/api/v1/engine` | viewer | Active answer engine (local or LLM model name) |
| `GET` | `/api/v1/controls` | viewer | Unified control catalog with SOC 2 and ISO 27001 mappings |
| `POST` | `/api/v1/documents` | editor | Upload a policy, SOC 2 report or ISO 27001 document (multipart: `file`, `doc_type`, optional `title`). 201 when created, 200 when identical content already exists. |
| `GET` | `/api/v1/documents?doc_type=` | viewer | List documents |
| `GET` | `/api/v1/documents/{id}` | viewer | Document with its chunks |
| `DELETE` | `/api/v1/documents/{id}` | admin | Delete (409 if cited by an approved answer) |
| `POST` | `/api/v1/questionnaires` | editor | Upload a questionnaire (multipart: `file` CSV/XLSX/JSON, optional `name`, `customer`) |
| `GET` | `/api/v1/questionnaires` | viewer | List with progress counts |
| `GET` | `/api/v1/questionnaires/{id}` | viewer | Questions, answers, evidence, confidence breakdown |
| `POST` | `/api/v1/questionnaires/{id}/generate` | editor | Map controls, retrieve evidence, draft and score answers. Body `{"regenerate": true}` re-drafts unlocked answers. |
| `POST` | `/api/v1/questionnaires/{id}/transition` | editor / reviewer | Bulk status change (`to_status`, optional `note`, optional `answer_ids`). Per-answer rules still apply; refusals are returned in `skipped`. |
| `GET` | `/api/v1/questionnaires/{id}/export?mode=draft\|final` | viewer | Excel download. `final` requires every answer approved (409 otherwise). |
| `GET` | `/api/v1/questionnaires/{id}/audit` | viewer | Audit trail for the questionnaire and its answers |
| `GET` | `/api/v1/answers/{id}` | viewer | One answer |
| `PATCH` | `/api/v1/answers/{id}` | editor | Edit answer text (`draft`, `needs_changes`, `rejected` only) |
| `POST` | `/api/v1/answers/{id}/transition` | editor / reviewer | `{"to_status": "...", "note": "..."}` |
| `GET` | `/api/v1/answers/{id}/audit` | viewer | Audit trail for one answer |
| `GET` | `/api/v1/dashboard` | viewer | Executive dashboard aggregates |

## Examples

```bash
TOKEN=local-editor-token-change-me
API=http://localhost:8000/api/v1

# Upload evidence
curl -sS -H "Authorization: Bearer $TOKEN" -F doc_type=policy \
  -F file=@sample_data/policies/02_access_control_policy.md $API/documents

# Upload a questionnaire and generate answers
QID=$(curl -sS -H "Authorization: Bearer $TOKEN" \
  -F file=@sample_data/questionnaires/brightpath_customer_security_questionnaire.xlsx \
  -F customer="Example Retail Co. (fictional)" $API/questionnaires | python -c "import sys,json;print(json.load(sys.stdin)['id'])")
curl -sS -X POST -H "Authorization: Bearer $TOKEN" $API/questionnaires/$QID/generate

# Submit everything for review, then approve as a reviewer
curl -sS -X POST -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"to_status":"in_review"}' $API/questionnaires/$QID/transition
curl -sS -X POST -H "Authorization: Bearer local-reviewer-token-change-me" -H 'Content-Type: application/json' \
  -d '{"to_status":"approved"}' $API/questionnaires/$QID/transition

# Download the completed questionnaire
curl -sS -H "Authorization: Bearer $TOKEN" -o completed.xlsx "$API/questionnaires/$QID/export?mode=final"
```

## Answer object (abridged, real output from the sample dataset)

```json
{
  "answer_text": "Yes. Multi-factor authentication is enforced for all workforce access to corporate applications, the cloud provider console and production systems [E1]. Control: Multi-factor authentication is enforced for all workforce access to production systems via the corporate identity provider [E2].",
  "status": "draft",
  "confidence": 0.86,
  "confidence_band": "high",
  "controls": ["IAM-01", "IAM-02"],
  "engine": "local-extractive-v1",
  "insufficient_evidence": false,
  "evidence": [
    {"label": "E1", "document_title": "Access Control Policy", "document_type": "policy",
     "section": "Access Control Policy > Authentication", "page": null, "excerpt": "Single sign-on through ..."},
    {"label": "E2", "document_title": "SOC 2 Type II Report Excerpt - Brightpath Cloud (Sample)", "document_type": "soc2_report",
     "section": "... > Section 4 - Selected controls and tests of operating effectiveness > CC6.1 Logical access", "excerpt": "Control: Multi-factor ..."}
  ]
}
```

## Errors

| Status | Meaning |
| --- | --- |
| 400 | Empty file or content that does not match its extension |
| 401 | Missing or invalid token |
| 403 | Role too low, or separation-of-duties violation |
| 404 | Unknown id |
| 409 | Invalid workflow transition, locked answer, final export before approval, document still cited |
| 413 | File larger than `MAX_UPLOAD_MB` |
| 415 | File type not allowed |
| 422 | Validation error (bad `doc_type`, missing reviewer note, unparseable questionnaire) |
