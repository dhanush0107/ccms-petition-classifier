"""Evaluate the full pipeline (rules + model + referee) with out-of-fold model
probabilities, so no petition is scored by a model that saw its label.

Usage: python training/evaluate.py work/parsed.json   (after training/train.py)
Writes docs/evaluation.md
"""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ccms.classify import decide  # noqa: E402
from ccms.knowledge import classify_entity  # noqa: E402
from ccms.parse import Petition  # noqa: E402


def petition_from(p: dict) -> Petition:
    pet = Petition(pages=p["pages"], full_text="\n".join(p["pages"]))
    pet.respondents, pet.relief, pet.prayer = p["respondents"], p["relief"], p["prayer"]
    pet.court, pet.case_type, pet.warnings = p["court"], p["case_type"], list(p["warnings"])
    return pet


def baseline(ents) -> tuple[str, str | None]:
    """Roughly today's CCMS: look at respondent 1 only, take the department it names."""
    if not ents:
        return "Private", None
    e = ents[0]
    party = e.sector if e.sector != "Unknown" else "Private"
    return party, (e.department if party == "State" and e.department and not e.department.startswith("AMBIG") else None)


def score(rows):
    n = len(rows)
    party = sum(r["p_party"] == r["t_party"] for r in rows)
    st = [r for r in rows if r["t_party"] == "State"]
    dept = sum(r["p_party"] == "State" and r["p_dept"] == r["t_dept"] for r in st)
    exact = sum(r["p_party"] == r["t_party"] and (r["t_party"] != "State" or r["p_dept"] == r["t_dept"]) for r in rows)
    missed_state = sum(r["t_party"] == "State" and r["p_party"] != "State" for r in rows)
    return dict(n=n, party=party / n, dept=dept / max(1, len(st)), exact=exact / n, missed_state=missed_state)


def main(parsed_path: Path) -> None:
    parsed = json.loads(parsed_path.read_text())
    labels = {r["file"]: r for r in csv.DictReader(open(ROOT / "data" / "labels_clean.csv", newline="", encoding="utf-8"))}
    out = ["# Evaluation", "",
           "All numbers use **out-of-fold** model probabilities: each petition is scored by a model trained without it.",
           "Truth = `data/labels_clean.csv` (see `docs/data_findings.md`). Rules need no training, so they are applied as-is.", ""]
    for fold in ["random", "group"]:
        o = json.load(open(ROOT / "work" / f"oof_{fold}.json"))
        rows, base_rows, base_orig = [], [], []
        for f, probs in zip(o["files"], o["probs"]):
            p, lab = parsed[f], labels[f]
            ents = [classify_entity(s) for s in p["respondents"]]
            d = decide(petition_from(p), ents, probs)
            t = dict(t_party=lab["party"], t_dept=lab["department"] or None)
            rows.append(dict(**t, p_party=d.party, p_dept=d.department, conf=d.confidence, review=d.needs_review, file=f))
            bp, bd = baseline(ents)
            base_rows.append(dict(**t, p_party=bp, p_dept=bd))
            base_orig.append(dict(t_party=lab["orig_party"], t_dept=lab["orig_department"] or None, p_party=d.party, p_dept=d.department))
        s_all, s_base = score(rows), score(base_rows)
        auto = [r for r in rows if not r["review"]]
        flag = [r for r in rows if r["review"]]
        s_auto, s_flag = score(auto), score(flag) if flag else None
        title = {"random": "5-fold stratified (same kinds of petition seen in training)",
                 "group": "5-fold grouped by relief template (subjects never seen in training)"}[fold]
        out += [f"## {title}", "",
                "| | n | party acc. | department acc. (State cases) | exact match | State cases missed |",
                "|---|---|---|---|---|---|",
                f"| **This prototype** | {s_all['n']} | {s_all['party']:.1%} | {s_all['dept']:.1%} | {s_all['exact']:.1%} | {s_all['missed_state']} |",
                f"| — auto-accepted (needs_review = false) | {s_auto['n']} | {s_auto['party']:.1%} | {s_auto['dept']:.1%} | {s_auto['exact']:.1%} | {s_auto['missed_state']} |"]
        if s_flag:
            out.append(f"| — flagged for review | {s_flag['n']} | {s_flag['party']:.1%} | {s_flag['dept']:.1%} | {s_flag['exact']:.1%} | {s_flag['missed_state']} |")
        out += [f"| Baseline: respondent 1 only (like today's CCMS) | {s_base['n']} | {s_base['party']:.1%} | {s_base['dept']:.1%} | {s_base['exact']:.1%} | {s_base['missed_state']} |", ""]
        so = score(base_orig)
        out += [f"Agreement with the *original, uncleaned* labels.csv: exact {so['exact']:.1%} (the gap is the label noise we corrected).", ""]
        out += ["Review rate: " + f"{len(flag)}/{len(rows)} ({len(flag)/len(rows):.1%})", ""]
        # calibration
        bins = [(0, .5), (.5, .8), (.8, .9), (.9, .95), (.95, 1.01)]
        out += ["| confidence | cases | exact-match accuracy |", "|---|---|---|"]
        for lo, hi in bins:
            b = [r for r in rows if lo <= r["conf"] < hi]
            if b:
                out.append(f"| {lo:.2f}–{min(hi,1):.2f} | {len(b)} | {score(b)['exact']:.1%} |")
        out.append("")
        errs = [r for r in rows if not (r["p_party"] == r["t_party"] and (r["t_party"] != "State" or r["p_dept"] == r["t_dept"]))]
        if errs:
            out += ["Errors:", ""] + [f"- `{r['file']}` truth {r['t_party']}/{r['t_dept']} → predicted {r['p_party']}/{r['p_dept']} (conf {r['conf']:.2f}, review={r['review']})" for r in errs[:40]]
            if len(errs) > 40:
                out.append(f"- … {len(errs) - 40} more")
            out.append("")
        print(fold, s_all, "auto", s_auto, "flagged", len(flag), "baseline", s_base)
    (ROOT / "docs" / "evaluation.md").write_text("\n".join(out))
    print("wrote docs/evaluation.md")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
