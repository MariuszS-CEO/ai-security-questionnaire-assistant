"""Question -> control mapping against the unified control catalog."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

CATALOG_PATH = Path(__file__).resolve().parent.parent / "data" / "control_catalog.json"


@dataclass(frozen=True)
class Control:
    id: str
    name: str
    domain: str
    soc2: tuple[str, ...]
    iso27001: tuple[str, ...]
    keywords: tuple[str, ...]


@dataclass(frozen=True)
class ControlMatch:
    control: Control
    score: float
    matched_keywords: tuple[str, ...]


@lru_cache
def load_catalog() -> tuple[Control, ...]:
    data = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    return tuple(
        Control(
            id=c["id"],
            name=c["name"],
            domain=c["domain"],
            soc2=tuple(c["soc2"]),
            iso27001=tuple(c["iso27001"]),
            keywords=tuple(k.lower() for k in c["keywords"]),
        )
        for c in data["controls"]
    )


def control_by_id(control_id: str) -> Control | None:
    return next((c for c in load_catalog() if c.id == control_id), None)


@lru_cache(maxsize=4096)
def _kw_pattern(keyword: str) -> re.Pattern[str]:
    return re.compile(r"(?<![a-z0-9])" + re.escape(keyword) + r"(?![a-z0-9])")


def map_controls(question: str, max_controls: int = 3, min_score: float = 1.0) -> list[ControlMatch]:
    """Deterministically map a question to catalog controls.

    Multi-word keyword phrases weigh more than single words, and a phrase that has already
    matched suppresses the single words it contains so "encryption at rest" is not double counted.
    """
    text = question.lower()
    matches: list[ControlMatch] = []
    for control in load_catalog():
        score = 0.0
        hit: list[str] = []
        consumed: list[tuple[int, int]] = []
        for kw in sorted(control.keywords, key=len, reverse=True):
            for m in _kw_pattern(kw).finditer(text):
                span = m.span()
                if any(s <= span[0] and span[1] <= e for s, e in consumed):
                    continue
                consumed.append(span)
                score += 2.0 if " " in kw or "-" in kw else 1.0
                hit.append(kw)
                break
        if score >= min_score:
            matches.append(ControlMatch(control=control, score=score, matched_keywords=tuple(hit)))
    matches.sort(key=lambda m: (-m.score, m.control.id))
    return matches[:max_controls]
