# Evaluation

All numbers use **out-of-fold** model probabilities: each petition is scored by a model trained without it.
Truth = `data/labels_clean.csv` (see `docs/data_findings.md`). Rules need no training, so they are applied as-is.

## 5-fold stratified (same kinds of petition seen in training)

| | n | party acc. | department acc. (State cases) | exact match | State cases missed |
|---|---|---|---|---|---|
| **This prototype** | 1500 | 100.0% | 100.0% | 100.0% | 0 |
| — auto-accepted (needs_review = false) | 1500 | 100.0% | 100.0% | 100.0% | 0 |
| Baseline: respondent 1 only (like today's CCMS) | 1500 | 94.6% | 83.5% | 89.8% | 81 |

Agreement with the *original, uncleaned* labels.csv: exact 89.7% (the gap is the label noise we corrected).

Review rate: 0/1500 (0.0%)

| confidence | cases | exact-match accuracy |
|---|---|---|
| 0.80–0.90 | 47 | 100.0% |
| 0.90–0.95 | 31 | 100.0% |
| 0.95–1.00 | 1422 | 100.0% |

## 5-fold grouped by relief template (subjects never seen in training)

| | n | party acc. | department acc. (State cases) | exact match | State cases missed |
|---|---|---|---|---|---|
| **This prototype** | 1500 | 100.0% | 100.0% | 100.0% | 0 |
| — auto-accepted (needs_review = false) | 913 | 100.0% | 100.0% | 100.0% | 0 |
| — flagged for review | 587 | 100.0% | 100.0% | 100.0% | 0 |
| Baseline: respondent 1 only (like today's CCMS) | 1500 | 94.6% | 83.5% | 89.8% | 81 |

Agreement with the *original, uncleaned* labels.csv: exact 89.7% (the gap is the label noise we corrected).

Review rate: 587/1500 (39.1%)

| confidence | cases | exact-match accuracy |
|---|---|---|
| 0.50–0.80 | 587 | 100.0% |
| 0.80–0.90 | 255 | 100.0% |
| 0.90–0.95 | 4 | 100.0% |
| 0.95–1.00 | 654 | 100.0% |
