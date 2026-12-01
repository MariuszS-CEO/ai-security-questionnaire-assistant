import io

from openpyxl import load_workbook

from .conftest import ADMIN, EDITOR, REVIEWER, REVIEWER_2, VIEWER, upload_sample


def _answers(client, qn_id):
    r = client.get(f"/api/v1/questionnaires/{qn_id}", headers=VIEWER)
    assert r.status_code == 200
    return {q["external_ref"]: q for q in r.json()["questions"]}


def test_end_to_end_workflow(client):
    qn_id = upload_sample(client)

    # Generate answers (editor).
    r = client.post(f"/api/v1/questionnaires/{qn_id}/generate", headers=EDITOR, json={})
    assert r.status_code == 200, r.text
    gen = r.json()
    assert gen["generated"] == 30
    assert gen["engine"] == "local-extractive-v1"
    assert 1 <= gen["insufficient"] <= 6

    qs = _answers(client, qn_id)
    mfa = qs["IAM-1"]["answer"]
    assert mfa["status"] == "draft"
    assert mfa["answer_text"].startswith("Yes.")
    assert "IAM-02" in mfa["controls"]
    assert mfa["confidence"] >= 0.6 and mfa["confidence_band"] in {"medium", "high"}
    assert mfa["evidence"], "evidence references expected"
    ev = mfa["evidence"][0]
    assert ev["document_title"] and ev["excerpt"] and ev["label"].startswith("E")
    assert f"[{ev['label']}]" in mfa["answer_text"]
    assert set(mfa["confidence_breakdown"]["components"]) == {
        "retrieval_strength",
        "evidence_coverage",
        "control_match",
        "corroboration",
    }

    fedramp = qs["GAP-1"]["answer"]
    assert fedramp["insufficient_evidence"] is True
    assert fedramp["evidence"] == []
    assert fedramp["confidence"] <= 0.25

    # Final export is blocked until everything is approved.
    assert client.get(f"/api/v1/questionnaires/{qn_id}/export?mode=final", headers=VIEWER).status_code == 409
    draft = client.get(f"/api/v1/questionnaires/{qn_id}/export?mode=draft", headers=VIEWER)
    assert draft.status_code == 200
    wb = load_workbook(io.BytesIO(draft.content))
    assert wb.sheetnames == ["Summary", "Questionnaire", "Evidence"]
    assert "DRAFT" in str(wb["Summary"]["B4"].value)

    # Reviewer workflow on a single answer.
    a_id = mfa["id"]
    assert (
        client.post(
            f"/api/v1/answers/{a_id}/transition", headers=VIEWER, json={"to_status": "in_review"}
        ).status_code
        == 403
    )
    r = client.post(f"/api/v1/answers/{a_id}/transition", headers=EDITOR, json={"to_status": "approved"})
    assert r.status_code == 409  # draft -> approved is not a valid transition
    r = client.post(f"/api/v1/answers/{a_id}/transition", headers=EDITOR, json={"to_status": "in_review"})
    assert r.status_code == 200 and r.json()["status"] == "in_review"
    r = client.post(f"/api/v1/answers/{a_id}/transition", headers=EDITOR, json={"to_status": "approved"})
    assert r.status_code == 403  # editors cannot approve
    r = client.post(
        f"/api/v1/answers/{a_id}/transition", headers=REVIEWER, json={"to_status": "needs_changes"}
    )
    assert r.status_code == 422  # note required
    r = client.post(
        f"/api/v1/answers/{a_id}/transition",
        headers=REVIEWER,
        json={"to_status": "needs_changes", "note": "Mention FIDO2 keys for admins."},
    )
    assert r.json()["status"] == "needs_changes"

    # A reviewer who edits an answer cannot approve it themselves (separation of duties).
    r = client.patch(
        f"/api/v1/answers/{a_id}",
        headers=REVIEWER,
        json={"answer_text": mfa["answer_text"] + " Administrators use FIDO2 security keys."},
    )
    assert r.status_code == 200 and r.json()["version"] == 2 and r.json()["status"] == "draft"
    client.post(f"/api/v1/answers/{a_id}/transition", headers=EDITOR, json={"to_status": "in_review"})
    r = client.post(f"/api/v1/answers/{a_id}/transition", headers=REVIEWER, json={"to_status": "approved"})
    assert r.status_code == 403 and "Separation of duties" in r.json()["detail"]
    r = client.post(f"/api/v1/answers/{a_id}/transition", headers=REVIEWER_2, json={"to_status": "approved"})
    assert r.status_code == 200 and r.json()["reviewed_by"] == "reviewer-5"

    # Approved answers are locked against edits and regeneration.
    assert (
        client.patch(f"/api/v1/answers/{a_id}", headers=EDITOR, json={"answer_text": "x"}).status_code == 409
    )
    regen = client.post(
        f"/api/v1/questionnaires/{qn_id}/generate", headers=EDITOR, json={"regenerate": True}
    ).json()
    assert regen["skipped_locked"] == 1 and regen["generated"] == 29

    audit = client.get(f"/api/v1/answers/{a_id}/audit", headers=VIEWER).json()
    actions = [(e["action"], e["to_status"]) for e in audit]
    assert ("answer.generated", "draft") in actions
    assert ("answer.edited", "draft") in actions
    assert actions[-1] == ("answer.status_changed", "approved")

    # Bulk submit and approve the rest. Answers without evidence cannot be approved as generated.
    r = client.post(
        f"/api/v1/questionnaires/{qn_id}/transition", headers=EDITOR, json={"to_status": "in_review"}
    )
    assert len(r.json()["updated"]) == 29
    r = client.post(
        f"/api/v1/questionnaires/{qn_id}/transition", headers=REVIEWER, json={"to_status": "approved"}
    )
    no_evidence = {aid for aid, reason in r.json()["skipped"].items() if "no supporting evidence" in reason}
    assert len(no_evidence) == len(r.json()["skipped"]) >= 1
    assert len(r.json()["updated"]) == 29 - len(no_evidence)
    for aid in no_evidence:
        client.post(
            f"/api/v1/answers/{aid}/transition",
            headers=REVIEWER,
            json={"to_status": "needs_changes", "note": "Security team to confirm."},
        )
        client.patch(
            f"/api/v1/answers/{aid}",
            headers=EDITOR,
            json={"answer_text": "No. We do not currently offer this."},
        )
        client.post(f"/api/v1/answers/{aid}/transition", headers=EDITOR, json={"to_status": "in_review"})
        r = client.post(f"/api/v1/answers/{aid}/transition", headers=REVIEWER, json={"to_status": "approved"})
        assert r.status_code == 200, r.text
    detail = client.get(f"/api/v1/questionnaires/{qn_id}", headers=VIEWER).json()
    assert detail["status"] == "completed" and detail["approved_count"] == 30

    final = client.get(f"/api/v1/questionnaires/{qn_id}/export?mode=final", headers=VIEWER)
    assert final.status_code == 200
    assert final.headers["content-disposition"].endswith('_final.xlsx"')
    wb = load_workbook(io.BytesIO(final.content))
    ws = wb["Questionnaire"]
    header = [c.value for c in ws[1]]
    assert header[:6] == ["Ref", "Section", "Question", "Answer", "Status", "Confidence"]
    assert ws.max_row == 31
    assert all(ws.cell(row=i, column=5).value == "approved" for i in range(2, 32))
    assert wb["Evidence"].max_row > 20

    # Dashboard reflects the state.
    dash = client.get("/api/v1/dashboard", headers=VIEWER).json()
    assert dash["totals"]["questions"] == 30 and dash["totals"]["approved"] == 30
    assert dash["answers_by_status"]["approved"] == 30
    assert sum(b["count"] for b in dash["confidence_distribution"]) == 30
    assert {f["framework"] for f in dash["framework_coverage"]} == {"SOC 2", "ISO 27001"}
    assert dash["documents_by_type"] == {"policy": 12, "soc2_report": 1, "iso27001": 2, "other": 0}
    assert any(item["ref"] == "GAP-1" for item in dash["needs_attention"])


def test_document_deduplication_and_delete_rules(client):
    body = b"# Policy\n\nAll laptops use full disk encryption and EDR."
    files = {"file": ("p.md", body, "text/markdown")}
    r1 = client.post("/api/v1/documents", headers=EDITOR, files=files, data={"doc_type": "policy"})
    r2 = client.post("/api/v1/documents", headers=EDITOR, files=files, data={"doc_type": "policy"})
    assert r1.status_code == 201 and r2.status_code == 200 and r2.json()["created"] is False
    doc_id = r1.json()["document"]["id"]
    detail = client.get(f"/api/v1/documents/{doc_id}", headers=VIEWER).json()
    assert detail["chunks"][0]["section"] == "Policy"
    assert client.delete(f"/api/v1/documents/{doc_id}", headers=EDITOR).status_code == 403
    assert client.delete(f"/api/v1/documents/{doc_id}", headers=ADMIN).status_code == 204
    assert client.get(f"/api/v1/documents/{doc_id}", headers=VIEWER).status_code == 404


def test_generation_without_documents_reports_insufficient(client):
    r = client.post(
        "/api/v1/questionnaires",
        headers=EDITOR,
        files={"file": ("q.json", b'["Is MFA enforced?"]', "application/json")},
    )
    qn_id = r.json()["id"]
    gen = client.post(f"/api/v1/questionnaires/{qn_id}/generate", headers=EDITOR).json()
    assert gen["insufficient"] == 1
