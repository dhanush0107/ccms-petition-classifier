"""Turn a parsed petition into the text the model reads.

The same function is used in training and at inference, so they cannot drift.
Personal details of the petitioner (name/age/address lines, Aadhaar, mobile)
are dropped: they carry no signal about who must answer, and keeping them out
means the model can never learn from them.
"""
from __future__ import annotations

import re

from .knowledge import Entity, slug, subject_departments

_PII_LINE = re.compile(r"(?i)\b(?:s/o|d/o|w/o|aged about|residing at|aadhaar|mobile|solemnly affirm|vakalat)")


def scrub(text: str) -> str:
    lines = [ln for ln in text.splitlines() if not _PII_LINE.search(ln)]
    t = "\n".join(lines)
    t = re.sub(r"\b\d[\d\s]{7,}\d\b", " ", t)  # long digit runs (ids, phone numbers)
    return t


def hint_tokens(entities: list[Entity]) -> list[str]:
    toks = []
    sectors = [e.sector.lower() for e in entities]
    for i, s in enumerate(sectors[:3]):
        toks.append(f"zzr{'abc'[i]}_{s}")
    for s in sorted(set(sectors)):
        toks.append(f"zzhas_{s}")
    if len(set(sectors)) == 1 and sectors:
        toks.append(f"zzonly_{sectors[0]}")
    first_state = next((e for e in entities if e.sector == "State" and e.department), None)
    if first_state:
        toks.append("zzfirst_" + slug(first_state.department))
    for e in entities:
        for d, _ in e.named_departments:
            toks.append("zznamed_" + slug(d))
    return toks


def build_document(respondents: list[str], relief: str, prayer: str, body: str, entities: list[Entity]) -> str:
    subj = [f"zzsubject_{slug(d)}" for d in subject_departments(relief)]
    parts = [
        "respondents: " + " ; ".join(respondents),
        "relief: " + relief,
        "relief: " + relief,  # relief counted twice: it is the strongest subject signal
        "prayer: " + prayer,
        scrub(body),
        " ".join(hint_tokens(entities) + subj),
    ]
    return "\n".join(parts)
