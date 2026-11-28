"""Train the subject-matter model and export it to model/model.json.

Usage: python training/train.py work/parsed.json

Outputs
  model/model.json           - vocabulary, idf, coefficients (used by ccms/model.py)
  work/oof_random.json       - out-of-fold probabilities, 5-fold stratified
  work/oof_group.json        - out-of-fold probabilities, relief templates held out
  work/suspects.csv          - labels the cross-validated model strongly disagrees with
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold, StratifiedKFold

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "training"))
from ccms.features import build_document  # noqa: E402
from ccms.knowledge import classify_entity  # noqa: E402
from clean_labels import relief_key  # noqa: E402

TOKEN_PATTERN = r"(?u)\b[^\W\d][^\W\d]+\b"
NGRAM_MAX = 2
C = 20.0


def make_vec():
    return TfidfVectorizer(token_pattern=TOKEN_PATTERN, ngram_range=(1, NGRAM_MAX), min_df=2,
                           sublinear_tf=True, lowercase=True, dtype=np.float64)


def make_clf():
    return LogisticRegression(C=C, max_iter=5000)


def label_of(row) -> str:
    return row["department"] if row["party"] == "State" else row["party"]


def load(parsed_path: Path):
    parsed = json.loads(parsed_path.read_text())
    labels = list(csv.DictReader(open(ROOT / "data" / "labels_clean.csv", newline="", encoding="utf-8")))
    files, docs, y, groups = [], [], [], []
    for r in labels:
        p = parsed[r["file"]]
        ents = [classify_entity(s) for s in p["respondents"]]
        docs.append(build_document(p["respondents"], p["relief"], p["prayer"], "\n".join(p["pages"]), ents))
        y.append(label_of(r))
        files.append(r["file"])
        groups.append(relief_key(p["relief"]))
    return files, docs, np.array(y), np.array(groups), labels


def oof(docs, y, splitter, groups=None):
    probs = {}
    for tr, te in splitter.split(docs, y, groups):
        vec = make_vec()
        Xtr = vec.fit_transform([docs[i] for i in tr])
        clf = make_clf().fit(Xtr, y[tr])
        P = clf.predict_proba(vec.transform([docs[i] for i in te]))
        for row, i in zip(P, te):
            probs[i] = {c: float(p) for c, p in zip(clf.classes_, row)}
    return [probs[i] for i in range(len(docs))]


def main(parsed_path: Path) -> None:
    files, docs, y, groups, labels = load(parsed_path)
    print(f"{len(docs)} documents, {len(set(y))} classes")

    work = ROOT / "work"
    work.mkdir(exist_ok=True)
    o_rand = oof(docs, y, StratifiedKFold(5, shuffle=True, random_state=0))
    o_grp = oof(docs, y, GroupKFold(5), groups)
    for name, o in [("random", o_rand), ("group", o_grp)]:
        pred = [max(p, key=p.get) for p in o]
        acc = np.mean([a == b for a, b in zip(pred, y)])
        print(f"model-only out-of-fold accuracy ({name} folds): {acc:.4f}")
        json.dump({"files": files, "y": list(y), "probs": o}, open(work / f"oof_{name}.json", "w"))

    # suspects: confident disagreement under random folds
    with open(work / "suspects.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["file", "label", "p_label", "predicted", "p_pred", "labelled_by"])
        for f, lab, p, r in zip(files, y, o_rand, labels):
            top = max(p, key=p.get)
            if top != lab and p.get(lab, 0) < 0.2:
                w.writerow([f, lab, round(p.get(lab, 0), 3), top, round(p[top], 3), r["labelled_by"]])

    # final model on everything
    vec = make_vec()
    X = vec.fit_transform(docs)
    clf = make_clf().fit(X, y)
    vocab = {t: int(j) for t, j in vec.vocabulary_.items()}
    coef = {}
    for j in range(X.shape[1]):
        col = clf.coef_[:, j]
        nz = [[int(ci), round(float(wt), 5)] for ci, wt in enumerate(col) if abs(wt) >= 1e-3]
        if nz:
            coef[str(j)] = nz
    out = {
        "classes": [str(c) for c in clf.classes_],
        "vocabulary": vocab,
        "idf": [round(float(v), 6) for v in vec.idf_],
        "intercept": [round(float(v), 6) for v in clf.intercept_],
        "coef": coef,
        "token_pattern": TOKEN_PATTERN,
        "ngram_max": NGRAM_MAX,
        "meta": {"C": C, "n_train": len(docs), "features": int(X.shape[1]),
                 "trained_on": "data/labels_clean.csv"},
    }
    (ROOT / "model").mkdir(exist_ok=True)
    path = ROOT / "model" / "model.json"
    path.write_text(json.dumps(out, separators=(",", ":")))
    print(f"wrote {path} ({path.stat().st_size/1e6:.2f} MB, {X.shape[1]} features)")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
