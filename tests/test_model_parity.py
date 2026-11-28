"""The dependency-free runtime (ccms/model.py) must reproduce scikit-learn.

Needs the training extras (requirements-train.txt) and the data pack:
  CCMS_DATA=/path/to/ccms-ai-case-study pytest tests/test_model_parity.py
"""
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "training"))

PARSED = ROOT / "work" / "parsed.json"


@pytest.mark.skipif(not PARSED.exists(), reason="run training first (work/parsed.json)")
def test_runtime_matches_sklearn():
    sklearn = pytest.importorskip("sklearn")  # noqa: F841
    import numpy as np
    import train
    from ccms.model import LinearTextModel

    files, docs, y, groups, _ = train.load(PARSED)
    vec = train.make_vec()
    X = vec.fit_transform(docs)
    clf = train.make_clf().fit(X, y)
    m = LinearTextModel()
    idx = list(range(0, len(docs), 7))
    ref = clf.predict_proba(vec.transform([docs[i] for i in idx]))
    worst = 0.0
    for row, i in zip(ref, idx):
        got = m.predict_proba(docs[i])
        assert max(got, key=got.get) == clf.classes_[int(np.argmax(row))]
        worst = max(worst, max(abs(got[c] - p) for c, p in zip(clf.classes_, row)))
    assert worst < 0.02, worst
