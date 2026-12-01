"""Excel export of a completed questionnaire (openpyxl).

Every user- or document-derived cell is neutralised against spreadsheet formula injection
(values starting with = + - @ tab or CR are prefixed with an apostrophe).
"""

from __future__ import annotations

import io
from datetime import UTC, datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app.models import AnswerStatus, Questionnaire

_INJECTION_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
HEADER_FILL = PatternFill("solid", fgColor="1F2937")
BAND_FILL = {"high": "D1FAE5", "medium": "FEF3C7", "low": "FEE2E2"}


def safe_cell(value: object) -> object:
    if isinstance(value, str) and value.startswith(_INJECTION_PREFIXES):
        return "'" + value
    return value


def _header(ws: Worksheet, headers: list[str], widths: list[int]) -> None:
    ws.append(headers)
    for i, w in enumerate(widths, start=1):
        cell = ws.cell(row=1, column=i)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"


def build_workbook(qn: Questionnaire, final: bool, company_name: str) -> bytes:
    wb = Workbook()
    wb.properties.creator = company_name
    wb.properties.title = qn.name
    ws = wb.active
    assert ws is not None
    ws.title = "Questionnaire"
    _header(
        ws,
        ["Ref", "Section", "Question", "Answer", "Status", "Confidence", "Band", "Controls", "Evidence"],
        [8, 18, 50, 70, 14, 11, 9, 18, 40],
    )
    ev_ws = wb.create_sheet("Evidence")
    _header(
        ev_ws,
        ["Ref", "Label", "Document", "Type", "Section", "Page", "Score", "Excerpt"],
        [8, 7, 34, 13, 30, 6, 8, 90],
    )

    counts: dict[str, int] = {s.value: 0 for s in AnswerStatus}
    for q in qn.questions:
        ref = q.external_ref or f"Q{q.position}"
        a = q.answer
        if a is None:
            ws.append(
                [
                    safe_cell(ref),
                    safe_cell(q.section or ""),
                    safe_cell(q.text),
                    "",
                    "unanswered",
                    None,
                    "",
                    "",
                    "",
                ]
            )
            continue
        counts[a.status] = counts.get(a.status, 0) + 1
        ev_summary = (
            "; ".join(
                f"[{e.label}] {e.document.title}"
                + (f" - {e.section}" if e.section else "")
                + (f" p.{e.page}" if e.page else "")
                for e in a.evidence
            )
            or "No supporting evidence found"
        )
        ws.append(
            [
                safe_cell(ref),
                safe_cell(q.section or ""),
                safe_cell(q.text),
                safe_cell(a.answer_text),
                a.status,
                a.confidence,
                a.confidence_band,
                ", ".join(a.controls or []),
                safe_cell(ev_summary),
            ]
        )
        row = ws.max_row
        ws.cell(row=row, column=6).number_format = "0%"
        ws.cell(row=row, column=7).fill = PatternFill(
            "solid", fgColor=BAND_FILL.get(a.confidence_band, "FFFFFF")
        )
        for e in a.evidence:
            ev_ws.append(
                [
                    safe_cell(ref),
                    e.label,
                    safe_cell(e.document.title),
                    e.document.doc_type,
                    safe_cell(e.section or ""),
                    e.page,
                    round(e.score, 2),
                    safe_cell(e.excerpt),
                ]
            )
    for sheet in (ws, ev_ws):
        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(wrap_text=True, vertical="top")

    summary = wb.create_sheet("Summary", 0)
    summary.column_dimensions["A"].width = 28
    summary.column_dimensions["B"].width = 60
    rows: list[tuple[str, object]] = [
        ("Questionnaire", safe_cell(qn.name)),
        ("Customer", safe_cell(qn.customer or "")),
        ("Prepared by", safe_cell(company_name)),
        ("Export type", "FINAL - all answers approved" if final else "DRAFT - not approved for release"),
        ("Exported at (UTC)", datetime.now(UTC).strftime("%Y-%m-%d %H:%M")),
        ("Questions", len(qn.questions)),
    ]
    rows += [(f"Answers: {k}", v) for k, v in counts.items()]
    for k, v in rows:
        summary.append([k, v])
        summary.cell(row=summary.max_row, column=1).font = Font(bold=True)
    if not final:
        summary.append([])
        summary.append(["Notice", "Draft export. Answers have not all been approved by a reviewer."])
        summary.cell(row=summary.max_row, column=2).font = Font(bold=True, color="B91C1C")

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
