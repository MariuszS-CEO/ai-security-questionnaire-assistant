"""Operational commands.

python -m app.cli load-sample [--generate]   # ingest the fictional sample company dataset
python -m app.cli demo                        # load sample, generate answers, export draft xlsx
"""

from __future__ import annotations

import argparse
import asyncio
import io
import json
import os
import sys
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import select
from starlette.datastructures import Headers

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import Questionnaire
from app.services.answering import generate_answers
from app.services.export import build_workbook
from app.services.ingestion import ingest_document, ingest_questionnaire
from app.services.uploads import DOCUMENT_EXTENSIONS, QUESTIONNAIRE_EXTENSIONS, read_validated

DEFAULT_SAMPLE_DIR = Path(
    os.environ.get("ASQA_SAMPLE_DIR", Path(__file__).resolve().parents[2] / "sample_data")
)
DOC_FOLDERS = {"policies": "policy", "soc2": "soc2_report", "iso27001": "iso27001"}
SAMPLE_QUESTIONNAIRE = "questionnaires/brightpath_customer_security_questionnaire.csv"
ACTOR = "cli-sample-loader"


def _validated(path: Path, allowed: set[str]):  # type: ignore[no-untyped-def]
    upload = UploadFile(file=io.BytesIO(path.read_bytes()), filename=path.name, headers=Headers({}))
    return asyncio.run(read_validated(upload, allowed, get_settings().max_upload_bytes))


def load_sample(sample_dir: Path, generate: bool) -> str:
    settings = get_settings()
    with SessionLocal() as db:
        for folder, doc_type in DOC_FOLDERS.items():
            for path in sorted((sample_dir / folder).glob("*")):
                if path.suffix.lower() not in DOCUMENT_EXTENSIONS:
                    continue
                doc, created = ingest_document(
                    db, _validated(path, DOCUMENT_EXTENSIONS), doc_type, None, ACTOR, settings
                )
                state = "added" if created else "exists"
                print(f"{state:7} {doc_type:12} {doc.title} ({doc.chunk_count} chunks)")
        q_path = sample_dir / SAMPLE_QUESTIONNAIRE
        existing = db.scalar(select(Questionnaire).where(Questionnaire.source_filename == q_path.name))
        if existing:
            qn = existing
            print(f"exists  questionnaire {qn.name}")
        else:
            qn = ingest_questionnaire(
                db,
                _validated(q_path, QUESTIONNAIRE_EXTENSIONS),
                "Customer security questionnaire (sample)",
                "Example Retail Co. (fictional)",
                ACTOR,
                settings,
            )
            print(f"added   questionnaire {qn.name} ({len(qn.questions)} questions)")
        if generate:
            summary = generate_answers(db, qn, settings, ACTOR)
            print(json.dumps(summary.__dict__))
        return qn.id


def demo(sample_dir: Path, out: Path) -> None:
    qn_id = load_sample(sample_dir, generate=True)
    with SessionLocal() as db:
        qn = db.get(Questionnaire, qn_id)
        assert qn is not None
        out.write_bytes(build_workbook(qn, final=False, company_name=get_settings().company_name))
        for q in qn.questions:
            a = q.answer
            if a is None:
                continue
            ev = ", ".join(
                f"{e.label}:{e.document.title}" + (f" / {e.section}" if e.section else "") for e in a.evidence
            )
            print(f"\n[{q.external_ref}] {q.text}")
            print(f"  -> ({a.confidence:.2f} {a.confidence_band}) {a.answer_text}")
            print(f"  evidence: {ev or 'none'}")
    print(f"\nDraft workbook written to {out}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="asqa")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_load = sub.add_parser("load-sample", help="Load the fictional sample dataset")
    p_load.add_argument("--dir", type=Path, default=DEFAULT_SAMPLE_DIR)
    p_load.add_argument("--generate", action="store_true", help="Also generate answers")
    p_demo = sub.add_parser("demo", help="Load sample, generate answers and export a draft workbook")
    p_demo.add_argument("--dir", type=Path, default=DEFAULT_SAMPLE_DIR)
    p_demo.add_argument("--out", type=Path, default=Path("sample_questionnaire_draft.xlsx"))
    args = parser.parse_args(argv)
    if args.cmd == "load-sample":
        load_sample(args.dir, args.generate)
    elif args.cmd == "demo":
        demo(args.dir, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
