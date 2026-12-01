import io
import json

import pytest
from openpyxl import Workbook

from app.services.document_parser import DocumentParseError, parse_document
from app.services.questionnaire_parser import QuestionnaireParseError, parse_questionnaire

from .conftest import SAMPLE_DIR


def _minimal_pdf(lines: list[str]) -> bytes:
    """Build a tiny, valid single-page PDF with the given text lines (no extra deps)."""
    stream = "BT /F1 12 Tf 72 720 Td 14 TL " + " ".join(f"({ln}) Tj T*" for ln in lines) + " ET"
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(out.tell())
        out.write(f"{i} 0 obj\n{body}\nendobj\n".encode("latin-1"))
    xref = out.tell()
    out.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets:
        out.write(f"{off:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return out.getvalue()


def test_csv_questionnaire_sample():
    content = (SAMPLE_DIR / "questionnaires" / "brightpath_customer_security_questionnaire.csv").read_bytes()
    qs = parse_questionnaire(content, ".csv")
    assert len(qs) == 30
    assert qs[0].external_ref == "GOV-1"
    assert qs[0].section == "Governance"
    assert qs[-1].position == 30


def test_xlsx_and_json_samples_match_csv():
    base = SAMPLE_DIR / "questionnaires" / "brightpath_customer_security_questionnaire"
    csv_q = parse_questionnaire(base.with_suffix(".csv").read_bytes(), ".csv")
    xlsx_q = parse_questionnaire(base.with_suffix(".xlsx").read_bytes(), ".xlsx")
    json_q = parse_questionnaire(base.with_suffix(".json").read_bytes(), ".json")
    assert [q.text for q in csv_q] == [q.text for q in xlsx_q] == [q.text for q in json_q]


def test_xlsx_alternate_headers_and_blank_rows():
    wb = Workbook()
    ws = wb.active
    ws.append(["#", "Domain", "Question Text"])
    ws.append([1, "Access", "Do you enforce MFA?"])
    ws.append([None, None, None])
    ws.append([2, "Crypto", "Is data encrypted at rest?"])
    buf = io.BytesIO()
    wb.save(buf)
    qs = parse_questionnaire(buf.getvalue(), ".xlsx")
    assert [(q.external_ref, q.section) for q in qs] == [("1", "Access"), ("2", "Crypto")]


def test_json_list_of_strings():
    qs = parse_questionnaire(json.dumps(["Do you have a SOC 2 report?"]).encode(), ".json")
    assert qs[0].text.startswith("Do you have")


def test_missing_question_column_rejected():
    with pytest.raises(QuestionnaireParseError):
        parse_questionnaire(b"foo,bar\n1,2\n", ".csv")


def test_question_limit_enforced():
    rows = "question\n" + "\n".join(f"Q{i}?" for i in range(20))
    with pytest.raises(QuestionnaireParseError):
        parse_questionnaire(rows.encode(), ".csv", limit=10)


def test_markdown_chunks_keep_section_trail():
    content = (SAMPLE_DIR / "policies" / "02_access_control_policy.md").read_bytes()
    parsed = parse_document(content, ".md")
    assert parsed.title == "Access Control Policy"
    sections = {c.section for c in parsed.chunks}
    assert "Access Control Policy > Authentication" in sections


def test_pdf_chunks_carry_page_numbers():
    pdf = _minimal_pdf(["Backups are encrypted and restore tested quarterly.", "RTO is four hours."])
    parsed = parse_document(pdf, ".pdf")
    assert parsed.page_count == 1
    assert parsed.chunks[0].page == 1
    assert "restore tested quarterly" in parsed.chunks[0].text


def test_empty_document_rejected():
    with pytest.raises(DocumentParseError):
        parse_document(b"# Title only\n", ".md")
