"""Pure-Python inference for the TF-IDF + logistic-regression model.

Training uses scikit-learn (training/train.py); the fitted vocabulary, idf
weights and coefficients are exported to model/model.json. Reproducing the
maths here keeps the deployed service tiny (no numpy/scipy/sklearn), fast to
cold-start, and fully offline. tests/test_model_parity.py checks this matches
scikit-learn's predict_proba.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[1] / "model" / "model.json"


class LinearTextModel:
    def __init__(self, path: Path | str = DEFAULT_PATH):
        m = json.loads(Path(path).read_text())
        self.classes: list[str] = m["classes"]
        self.vocab: dict[str, int] = m["vocabulary"]
        self.idf: list[float] = m["idf"]
        self.intercept: list[float] = m["intercept"]
        # coef stored sparse per feature: {feature_index: [[class_index, weight], ...]}
        self.coef: dict[int, list[tuple[int, float]]] = {int(k): v for k, v in m["coef"].items()}
        self.token_re = re.compile(m["token_pattern"])
        self.ngram_max: int = m["ngram_max"]
        self.meta = m.get("meta", {})

    def _features(self, text: str) -> dict[int, float]:
        toks = self.token_re.findall(text.lower())
        grams = list(toks)
        for n in range(2, self.ngram_max + 1):
            grams += [" ".join(toks[i:i + n]) for i in range(len(toks) - n + 1)]
        counts: dict[int, int] = {}
        for g in grams:
            j = self.vocab.get(g)
            if j is not None:
                counts[j] = counts.get(j, 0) + 1
        vec = {j: (1.0 + math.log(c)) * self.idf[j] for j, c in counts.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {j: v / norm for j, v in vec.items()}

    def predict_proba(self, text: str) -> dict[str, float]:
        scores = list(self.intercept)
        for j, v in self._features(text).items():
            for ci, w in self.coef.get(j, ()):
                scores[ci] += v * w
        mx = max(scores)
        exps = [math.exp(s - mx) for s in scores]
        z = sum(exps)
        return {c: e / z for c, e in zip(self.classes, exps)}

    def top_terms(self, text: str, cls: str, k: int = 6) -> list[str]:
        """Words in this document that pushed hardest towards `cls` (for the explanation)."""
        ci = self.classes.index(cls)
        inv = getattr(self, "_inv", None)
        if inv is None:
            inv = self._inv = {j: t for t, j in self.vocab.items()}
        contrib = []
        for j, v in self._features(text).items():
            w = next((w for c, w in self.coef.get(j, ()) if c == ci), 0.0)
            t = inv[j]
            if w > 0 and not t.startswith("zz") and " zz" not in t:
                contrib.append((v * w, t))
        contrib.sort(reverse=True)
        out, seen = [], set()
        for _, t in contrib:
            if any(t in s or s in t for s in seen):
                continue
            seen.add(t)
            out.append(t)
            if len(out) == k:
                break
        return out
