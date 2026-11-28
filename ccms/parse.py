"""Read a petition PDF and pull out the parts that decide who must answer:
the respondents, the prayer (relief sought), the court and the case type."""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

from pypdf import PdfReader
from pypdf.errors import PdfReadError

MIN_TEXT_CHARS = 200  # below this the PDF is treated as scanned / unreadable


class NotAPdf(ValueError):
    pass


@dataclass
class Petition:
    pages: list[str]
    full_text: str
    court: str | None = None
    case_type: str | None = None
    respondents: list[str] = field(default_factory=list)
    respondents_page: int | None = None      # 1-based page of the cause title
    petitioner_block: str = ""
    prayer: str = ""
    relief: str = ""
    warnings: list[str] = field(default_factory=list)

    @property
    def has_text(self) -> bool:
        return len(self.full_text.strip()) >= MIN_TEXT_CHARS


def read_pdf(data: bytes) -> list[str]:
    if not data[:1024].lstrip().startswith(b"%PDF"):
        raise NotAPdf("file is not a PDF")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception as exc:  # pragma: no cover
                raise NotAPdf("PDF is password protected") from exc
        return [(p.extract_text() or "") for p in reader.pages]
    except PdfReadError as exc:
        raise NotAPdf(f"could not read PDF: {exc}") from exc


_VS_RE = re.compile(r"(?im)^[ \t]*[-–—]*[ \t]*(?:vs\.?|v/s\.?|v\.|versus)[ \t]*[-–—]*[ \t]*$")
_RESP_END_RE = re.compile(r"(?i)\.{2,}\s*(?:respondents?|opposite\s+part(?:y|ies)|defendants?)\b|^\s*(?:respondents?)\s*$", re.M)
_PET_END_RE = re.compile(r"(?i)\.{2,}\s*(?:petitioners?|appellants?|applicants?|complainants?)\b")
_ITEM_RE = re.compile(r"(?m)^[ \t]*(\d{1,2})[.)][ \t]+(?=\S)")
_CASE_RE = re.compile(r"\b(W\.P\.|W\.A\.|Cont\.P\.|W\.M\.P\.|C\.R\.P\.|O\.S\.A\.|Crl\.O\.P\.|S\.A\.|C\.M\.A\.|Rev\.Appl\.)\s*(\(MD\))?\s*No", re.I)
_PRAYER_RE = re.compile(r"(?is)prays?\s+that\s+(.*?)(?:,?\s*and\s+pass\s+such\s+further|\s*and\s+thus\s+render\s+justice|\bDated at\b|$)")


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip(" ,;\n")


def _split_items(block: str) -> list[str]:
    parts = _ITEM_RE.split(block)
    if len(parts) < 3:
        one = _clean(block)
        return [one] if one else []
    items = [_clean(parts[i]) for i in range(2, len(parts), 2)]
    return [i for i in items if i]


def parse_petition(pages: list[str]) -> Petition:
    full = "\n".join(pages)
    pet = Petition(pages=pages, full_text=full)
    if not pet.has_text:
        pet.warnings.append("no text layer (scanned or image-only PDF)")
        return pet

    head = "\n".join(pages[:3])
    pet.court = "Madurai Bench" if re.search(r"madurai\s+bench", head, re.I) else (
        "Madras" if re.search(r"high\s+court", head, re.I) else None)
    m = _CASE_RE.search(head)
    if m:
        pet.case_type = (m.group(1) + (m.group(2) or "")).replace(" ", "")

    # --- cause title: the block between "-Vs-" and "... Respondents" ---------
    candidates = []
    for vs in _VS_RE.finditer(full):
        end = _RESP_END_RE.search(full, vs.end())
        if not end or end.start() - vs.end() > 4000:
            continue
        block = full[vs.end():end.start()]
        items = _split_items(block)
        numbered = bool(_ITEM_RE.search(block))
        # petitioner block = text before the Vs back to the "... Petitioner" marker
        start = max(0, vs.start() - 2500)
        candidates.append((numbered, len(items), vs.start(), items, full[start:vs.start()]))
    if candidates:
        # prefer the full cause title (numbered list) over the short index-page title
        numbered, _, pos, items, before = sorted(candidates, key=lambda c: (c[0], c[1]), reverse=True)[0]
        pet.respondents = items
        pet.petitioner_block = before
        offset = 0
        for i, p in enumerate(pages):
            if offset <= pos < offset + len(p) + 1:
                pet.respondents_page = i + 1
                break
            offset += len(p) + 1
        if not numbered:
            pet.warnings.append("respondents are not numbered; parsed as one block")
    else:
        pet.warnings.append("could not find the cause title (no '-Vs-' ... 'Respondents' block)")

    # --- prayer / relief -----------------------------------------------------
    pm = _PRAYER_RE.search(full)
    if pm:
        pet.prayer = _clean(pm.group(1))
        rm = re.search(r"(?i)(?:direction\s+to|directed\s+to|namely,?)\s+(.*)", pet.prayer)
        pet.relief = _clean(rm.group(1)) if rm else pet.prayer
    else:
        pet.warnings.append("could not find the prayer")
    return pet
