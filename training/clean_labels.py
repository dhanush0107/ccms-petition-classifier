"""Build data/labels_clean.csv from the data pack's labels.csv.

Why: labels.csv is noisy (see docs/data_findings.md). Training and evaluating on
it as-is would teach the model the cell's mistakes. Every change is written out
with a reason so it can be audited.

Steps
 1. Renamed departments -> current name (e.g. "Revenue" -> "Revenue and Disaster
    Management"). "Industries" was split: quarry/mining cases go to Natural
    Resources, the rest to Industries, Investment Promotion and Commerce.
 2. Same relief, same answer: petitions that ask for the same relief are grouped;
    where a group has >= 3 cases and a clear majority (>= 60 %), minority labels
    are replaced by the majority. (Every department-level minority label we read
    contradicted the department named in the petition's own respondent list.)
 3. Manual corrections for single cases that a cross-validated model flagged and
    a human read confirmed (data/manual_corrections.csv).

Usage: python training/clean_labels.py <data-pack-dir> <parsed.json>
"""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ccms.knowledge import DEPARTMENT_SET  # noqa: E402

RENAMED_LABELS = {
    "Revenue": "Revenue and Disaster Management",
    "Agriculture": "Agriculture and Farmers Welfare",
    "Labour and Employment": "Labour Welfare and Skill Development",
    "Personnel and Administrative Reforms": "Human Resource Management",
    "Social Welfare and Nutritious Meal Programme": "Social Welfare and Women Empowerment",
    "Backward Classes, Most Backward Classes and Minorities Welfare": "Backward Classes and Minorities Welfare",
}
MINING = re.compile(r"quarr|mining|mineral|sand|granite|geology", re.I)


def relief_key(relief: str) -> str:
    """Template of a relief: place names (Title-case words) and numbers masked,
    so 'release water from the Melur tank' groups with '... the Bhavani tank'."""
    k = re.sub(r"\b[A-Z][a-z]+\b", "X", relief)
    k = re.sub(r"\d+", "9", k)
    return re.sub(r"\s+", " ", k).strip().lower()


def main(pack: Path, parsed_path: Path) -> None:
    parsed = json.loads(parsed_path.read_text())
    rows = list(csv.DictReader(open(pack / "labels.csv", newline="", encoding="utf-8")))
    for r in rows:
        r["orig_party"], r["orig_department"] = r["party"], r["department"]
        r["department"] = r["department"] or ""
        r["change"] = []
        d = r["department"]
        if d in RENAMED_LABELS:
            r["department"] = RENAMED_LABELS[d]
            r["change"].append(f"renamed department '{d}'")
        elif d == "Industries":
            rel = parsed[r["file"]]["relief"]
            r["department"] = "Natural Resources" if MINING.search(rel) else "Industries, Investment Promotion and Commerce"
            r["change"].append("renamed department 'Industries' (split by subject)")

    # step 2: relief-group consensus
    groups = defaultdict(list)
    for r in rows:
        groups[relief_key(parsed[r["file"]]["relief"])].append(r)
    for rel, g in groups.items():
        if len(g) < 3:
            continue
        votes = Counter((r["party"], r["department"]) for r in g if not (r["party"] == "State" and not r["department"]))
        if not votes:
            continue
        (mp, md), n = votes.most_common(1)[0]
        if n / len(g) < 0.6:
            continue
        for r in g:
            if (r["party"], r["department"]) != (mp, md):
                r["change"].append(f"relief-group consensus {n}/{len(g)}: '{r['party']}|{r['department'] or '-'}' -> '{mp}|{md or '-'}'")
                r["party"], r["department"] = mp, md

    # step 3: manual corrections
    mc_path = ROOT / "data" / "manual_corrections.csv"
    if mc_path.exists():
        by_file = {r["file"]: r for r in rows}
        for m in csv.DictReader(open(mc_path, newline="", encoding="utf-8")):
            r = by_file[m["file"]]
            r["change"].append(f"manual: '{r['party']}|{r['department'] or '-'}' -> '{m['party']}|{m['department'] or '-'}' ({m['reason']})")
            r["party"], r["department"] = m["party"], m["department"]

    for r in rows:
        if r["party"] != "State":
            r["department"] = ""
        assert r["party"] in {"State", "Central", "Private"}, r
        if r["party"] == "State" and r["department"] not in DEPARTMENT_SET:
            print("UNRESOLVED", r["file"], parsed[r["file"]]["relief"], parsed[r["file"]]["respondents"])

    out = ROOT / "data" / "labels_clean.csv"
    cols = ["file", "court", "party", "department", "orig_party", "orig_department", "labelled_by", "labelled_on", "change"]
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({**{c: r.get(c, "") for c in cols}, "change": "; ".join(r["change"])})
    changed = [r for r in rows if r["change"]]
    print(f"wrote {out} ({len(rows)} rows, {len(changed)} changed)")
    print(Counter(re.split(r" \d|:| '", c)[0] for r in changed for c in r["change"]))
    print("party changes by labeller:", Counter(r["labelled_by"] for r in rows if r["party"] != r["orig_party"]))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
