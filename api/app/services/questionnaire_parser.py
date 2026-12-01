"""Parse customer questionnaires from CSV, XLSX or JSON into normalized rows."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass

from openpyxl import load_workbook

QUESTION_HEADERS = ("question", "question text", "questions", "prompt", "requirement", "control question")
REF_HEADERS = ("id", "ref", "reference", "question id", "#", "no", "no.", "number", "item")
SECTION_HEADERS = ("section", "category", "domain", "area", "topic")


class QuestionnaireParseError(ValueError):
    pass


@dataclass(frozen=True)
class ParsedQuestion:
    position: int
    text: str
    external_ref: str | None
    section: str | None


def _pick(headers: list[str], candidates: tuple[str, ...]) -> int | None:
    norm = [h.strip().lower() for h in headers]
    for cand in candidates:
        if cand in norm:
            return norm.index(cand)
    return None


def _rows_to_questions(rows: list[list[str]], limit: int) -> list[ParsedQuestion]:
    rows = [r for r in rows if any((c or "").strip() for c in r)]
    if not rows:
        raise QuestionnaireParseError("Questionnaire is empty")
    header = [str(c or "") for c in rows[0]]
    q_idx = _pick(header, QUESTION_HEADERS)
    if q_idx is None:
        raise QuestionnaireParseError(
            "Could not find a question column. Expected a header such as 'Question' or 'Question Text'."
        )
    r_idx = _pick(header, REF_HEADERS)
    s_idx = _pick(header, SECTION_HEADERS)
    out: list[ParsedQuestion] = []
    for row in rows[1:]:
        cells = [str(c).strip() if c is not None else "" for c in row]

        def cell(i: int | None, cells: list[str] = cells) -> str | None:
            return cells[i] if i is not None and i < len(cells) and cells[i] else None

        text = cell(q_idx)
        if not text:
            continue
        ref, section = cell(r_idx), cell(s_idx)
        out.append(
            ParsedQuestion(
                position=len(out) + 1,
                text=text[:4000],
                external_ref=ref[:64] if ref else None,
                section=section[:255] if section else None,
            )
        )
        if len(out) > limit:
            raise QuestionnaireParseError(f"Questionnaire exceeds the {limit} question limit")
    if not out:
        raise QuestionnaireParseError("No questions found")
    return out


def parse_questionnaire(content: bytes, extension: str, limit: int = 2000) -> list[ParsedQuestion]:
    if extension == ".csv":
        text = content.decode("utf-8-sig")
        return _rows_to_questions(list(csv.reader(io.StringIO(text))), limit)
    if extension == ".xlsx":
        try:
            wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        except Exception as exc:  # openpyxl raises a variety of zip/xml errors
            raise QuestionnaireParseError("Unreadable XLSX workbook") from exc
        ws = wb.worksheets[0]
        rows = [["" if v is None else str(v) for v in r] for r in ws.iter_rows(values_only=True)]
        wb.close()
        return _rows_to_questions(rows, limit)
    if extension == ".json":
        try:
            data = json.loads(content.decode("utf-8-sig"))
        except json.JSONDecodeError as exc:
            raise QuestionnaireParseError(f"Invalid JSON: {exc.msg}") from exc
        items = data.get("questions") if isinstance(data, dict) else data
        if not isinstance(items, list):
            raise QuestionnaireParseError("JSON must be a list of questions or an object with 'questions'")
        json_rows: list[list[str]] = [["id", "section", "question"]]
        for i, item in enumerate(items, start=1):
            if isinstance(item, str):
                json_rows.append([str(i), "", item])
            elif isinstance(item, dict):
                q = item.get("question") or item.get("text") or ""
                json_rows.append([str(item.get("id", i)), str(item.get("section", "") or ""), str(q)])
        return _rows_to_questions(json_rows, limit)
    raise QuestionnaireParseError(f"Unsupported questionnaire format {extension}")
