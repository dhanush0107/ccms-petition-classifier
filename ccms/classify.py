"""Decide party + department for one petition, with confidence, evidence and a
needs_review flag.

Two independent readers, then a referee:
  1. Rules read the cause title: every respondent is tagged State / Central /
     Private (ccms/knowledge.py). The department comes from the FIRST State
     respondent (later respondents are often added as formal parties).
  2. The model reads the subject matter (relief, prayer, affidavit) and gives a
     probability for each department / Central / Private.
  3. The referee: when they agree, confidence is high. When they disagree, or
     the rules have nothing to go on, the model decides and the case is flagged.

Risk is not symmetric: calling a State case "Private" means no officer hears
of it (the WP 47321 problem). So any State respondent makes the case State, and
a non-State answer is flagged whenever the model gives State real probability.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .features import build_document
from .knowledge import AMBIGUOUS_OLD, DEPARTMENT_SET, Entity, classify_entity, subject_departments
from .parse import Petition

REVIEW_BELOW = 0.80          # overall confidence under this -> needs_review
STATE_RISK = 0.15            # non-State answer but model P(State) >= this -> needs_review
MINING = re.compile(r"quarr|mining|mineral|granite|sand mining|geology", re.I)


@dataclass
class Decision:
    party: str
    department: str | None
    confidence: float
    needs_review: bool
    evidence: str
    reason: str
    review_reasons: list[str] = field(default_factory=list)
    respondents: list[dict] = field(default_factory=list)
    model_top: list[tuple[str, float]] = field(default_factory=list)
    model_terms: list[str] = field(default_factory=list)
    relief: str = ""
    court: str | None = None
    case_type: str | None = None

    def api(self) -> dict:
        return {
            "party": self.party,
            "department": self.department,
            "confidence": round(self.confidence, 2),
            "needs_review": self.needs_review,
            "evidence": self.evidence,
            "reason": self.reason,
        }

    def detail(self) -> dict:
        d = self.api()
        d.update(
            review_reasons=self.review_reasons,
            respondents=self.respondents,
            model_top=[{"label": c, "p": round(p, 3)} for c, p in self.model_top],
            model_terms=self.model_terms,
            relief=self.relief,
            court=self.court,
            case_type=self.case_type,
        )
        return d


def _party_probs(probs: dict[str, float]) -> dict[str, float]:
    s = sum(p for c, p in probs.items() if c in DEPARTMENT_SET)
    return {"State": s, "Central": probs.get("Central", 0.0), "Private": probs.get("Private", 0.0)}


def _dept_probs(probs: dict[str, float]) -> dict[str, float]:
    d = {c: p for c, p in probs.items() if c in DEPARTMENT_SET}
    z = sum(d.values()) or 1.0
    return {c: p / z for c, p in d.items()}


def _who(text: str) -> str:
    """'The District Collector, Salem District, Salem.' -> 'The District Collector'."""
    return re.split(r",\s*(?:rep\.|represented)|,", text, maxsplit=1)[0].strip(" .")


def _short(text: str, n: int = 220) -> str:
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def decide(pet: Petition, entities: list[Entity], probs: dict[str, float], terms_fn=None) -> Decision:
    review: list[str] = list(pet.warnings)
    pp = _party_probs(probs)
    dp = _dept_probs(probs)
    ml_party = max(pp, key=pp.get)

    # ---------------- party --------------------------------------------------
    sectors = [e.sector for e in entities]
    known = [s for s in sectors if s != "Unknown"]
    if "Unknown" in sectors:
        review.append("a respondent could not be identified as State/Central/Private")
    if known:
        rule_party = "State" if "State" in known else "Central" if "Central" in known else "Private"
        party = rule_party
        if ml_party == rule_party:
            party_conf = 0.99 if len(set(known)) == 1 else 0.97
        elif pp[ml_party] < 0.8 and (len(set(known)) == 1 or rule_party == "State"):
            # model is unsure and the respondents are clear (or a State party is present)
            party_conf = 0.85
        else:
            party_conf = 0.70
            review.append(f"respondents say {rule_party}, subject matter suggests {ml_party} ({pp[ml_party]:.0%})")
    else:
        party = ml_party
        party_conf = min(pp[ml_party], 0.75)
        review.append("no respondents read from the cause title; party taken from subject matter only")

    if party != "State" and pp["State"] >= STATE_RISK:
        review.append(f"model gives State {pp['State']:.0%}; a missed State case is costly")
        party_conf = min(party_conf, 0.75)
    if len(set(known)) > 1:
        mix = ", ".join(sorted(set(known)))
        if party == "State" and "Central" in known:
            reason_mix = "a Union body is also a respondent, but the State must still answer"
        else:
            reason_mix = "a private party is also a respondent" if "Private" in known else f"respondents are mixed ({mix})"
    else:
        reason_mix = ""

    # ---------------- department --------------------------------------------
    department = None
    dept_conf = 1.0
    basis = ""
    decisive: Entity | None = None
    if party == "State":
        first_state = next((e for e in entities if e.sector == "State"), None)
        hint = first_state.department if first_state else None
        decisive = first_state
        rn = entities.index(first_state) + 1 if first_state else 0
        ml_dept = max(dp, key=dp.get) if dp else None
        if hint and hint.startswith("AMBIGUOUS:"):
            options = AMBIGUOUS_OLD[hint.split(":", 1)[1]]
            if MINING.search(pet.relief or ""):
                department, dept_conf = "Natural Resources", 0.9
            else:
                sub = {o: dp.get(o, 0.0) for o in options}
                department = max(sub, key=sub.get)
                z = sum(sub.values()) or 1.0
                dept_conf = max(0.6, min(0.95, sub[department] / z))
            basis = (f"R{rn} names the old '{hint.split(':', 1)[1].title()}' Department, since split; "
                     f"the relief is a matter for {department}")
        elif hint:
            department = hint
            if ml_dept == hint:
                dept_conf = 0.98
            elif dp.get(ml_dept, 0) >= 0.7:
                dept_conf = 0.65
                review.append(f"respondent points to {hint}; subject matter points to {ml_dept} ({dp[ml_dept]:.0%})")
            else:
                dept_conf = 0.88
            kind = first_state.basis
            if kind.startswith("names"):
                basis = f"R{rn} names the {hint} Department"
            elif kind.startswith("state body"):
                basis = f"R{rn} is a State body under {hint}"
            else:
                basis = f"R{rn} is an office under {hint}"
            basis += "; the relief agrees" if ml_dept == hint else ""
        else:
            # No department in the respondents (e.g. only the District Collector):
            # decide from the subject. Model and subject lexicon vote.
            hits = subject_departments(pet.relief)
            lex = None
            if hits:
                m = max(hits.values())
                best = [d for d, v in hits.items() if v == m]
                lex = best[0] if len(best) == 1 else max(best, key=lambda d: dp.get(d, 0.0))
            p_ml = dp.get(ml_dept, 0.0)
            if lex and lex == ml_dept:
                department, dept_conf = ml_dept, max(p_ml, 0.90)
            elif lex and p_ml < 0.6:
                department, dept_conf = lex, 0.60
            else:
                department, dept_conf = ml_dept, p_ml * (0.85 if lex else 1.0)
            who = _who(first_state.text) if first_state else "the respondents"
            basis = f"{who} names no department; the relief is a matter for {department}"
            if dept_conf < REVIEW_BELOW:
                review.append("respondents name no department (e.g. only the District Collector); "
                              f"subject points to {department} ({dept_conf:.0%})")
        if department not in DEPARTMENT_SET:  # safety net, should not happen
            review.append("department could not be matched to departments.csv")
            department = ml_dept
            dept_conf = min(dept_conf, 0.5)

    confidence = max(0.0, min(1.0, party_conf * dept_conf))
    if not pet.has_text:
        confidence = 0.0
    needs_review = confidence < REVIEW_BELOW or bool(review)

    # ---------------- evidence + reason --------------------------------------
    ev = []
    for i, e in enumerate(entities):
        if e is decisive or (party != "State" and e.sector == party):
            ev.append(f"R{i + 1}: {_short(e.text)}")
            if party != "State":
                break
    if not ev and entities:
        ev.append(f"R1: {_short(entities[0].text)}")
    if pet.relief:
        ev.append(f"Relief sought: {_short(pet.relief, 260)}")
    evidence = " | ".join(ev) if ev else "No readable text in the PDF."

    if party == "State":
        reason = f"State: {basis}" if basis else "State: decided from the subject matter"
    elif party == "Central":
        c = next((i for i, e in enumerate(entities) if e.sector == "Central"), None)
        reason = (f"Central: R{c + 1} ({_who(entities[c].text)}) is a Union body and no State body is a respondent"
                  if c is not None else "Central: decided from the subject matter")
    else:
        reason = ("Private: every respondent is a private person or body" if entities
                  else "Private: decided from the subject matter")
    if reason_mix:
        reason += f"; {reason_mix}"
    if not pet.has_text:
        reason = "PDF has no readable text (scanned image?); a person must read it"

    top = sorted(probs.items(), key=lambda kv: kv[1], reverse=True)[:3]
    target = department if party == "State" else party
    terms = terms_fn(target) if terms_fn and target else []

    return Decision(
        party=party, department=department if party == "State" else None,
        confidence=confidence, needs_review=needs_review, evidence=evidence, reason=reason,
        review_reasons=review,
        respondents=[{"n": i + 1, "text": e.text, "sector": e.sector, "department": e.department,
                      "basis": e.basis, "decisive": e is decisive and bool(e.department)} for i, e in enumerate(entities)],
        model_top=top, model_terms=terms, relief=pet.relief, court=pet.court, case_type=pet.case_type,
    )


class Classifier:
    def __init__(self, model=None):
        from .model import LinearTextModel
        self.model = model or LinearTextModel()

    def classify_petition(self, pet: Petition) -> Decision:
        if not pet.has_text:
            return Decision(
                party="State", department=None, confidence=0.0, needs_review=True,
                evidence="No readable text in the PDF.",
                reason="PDF has no readable text (scanned image?); defaulted to State so a person reads it",
                review_reasons=pet.warnings or ["no text layer"],
            )
        entities = [classify_entity(r) for r in pet.respondents]
        doc = build_document(pet.respondents, pet.relief, pet.prayer, pet.full_text, entities)
        probs = self.model.predict_proba(doc)
        return decide(pet, entities, probs, terms_fn=lambda c: self.model.top_terms(doc, c))

    def classify_bytes(self, data: bytes) -> Decision:
        from .parse import parse_petition, read_pdf
        return self.classify_petition(parse_petition(read_pdf(data)))
