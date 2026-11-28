# CCMS petition classifier (prototype)

Reads a Madras High Court petition PDF on the day it is filed and tells the Court Case Monitoring System
**whether the Tamil Nadu Government must answer it, and which of the 38 departments files the counter affidavit**.
It shows the text it relied on, says how sure it is, and flags the cases a person should check.

* **Live:** https://ccms-classifier.vercel.app (upload page)
* **API:** `POST https://ccms-classifier.vercel.app/api/classify` with form field `file` = the PDF

```bash
curl -F "file=@petition.pdf" https://ccms-classifier.vercel.app/api/classify
```

```json
{
  "party": "State",
  "department": "Social Welfare and Women Empowerment",
  "confidence": 0.95,
  "needs_review": false,
  "evidence": "R2: The Additional Chief Secretary to Government, Social Welfare & Women Empowerment Department, ... | Relief sought: release the arrears of salary of the petitioner, a noon meal organiser",
  "reason": "State: R2 names the Social Welfare and Women Empowerment Department; the relief agrees; a Union body is also a respondent, but the State must still answer"
}
```

`?detail=true` adds the full explanation (each respondent with its type, model alternatives, review reasons).
Errors come back as JSON `{"error": ...}` with 400 (no file / empty), 413 (> 4 MB) or 415 (not a PDF).
`GET /api/health` and `GET /api/departments` are also available.

## Results

Truth is the **cleaned** labels (see below). Every number uses out-of-fold model predictions. Full report: [docs/evaluation.md](docs/evaluation.md).

| | exact match (party + department) | State cases missed | sent to review |
|---|---|---|---|
| This prototype, 5-fold | **100 %** (1500/1500) | 0 | 0 % |
| This prototype, unseen subjects (relief templates held out) | **100 %** | 0 | 39 % (it asks when it does not know) |
| Respondent 1 only (roughly today's CCMS) | 89.8 % | 81 | n/a |
| Live deployment, all 1,500 PDFs through the public API | 1500/1500 | 0 | n/a |

Median response 0.8 s on the live service, about 8 ms of compute per petition.

## What we found in the data

`labels.csv` is wrong or out of date for **154 of 1,500 petitions**: renamed departments, "Union of India" named as a proforma
respondent on State matters, Central bodies (LIC, Railways, Income Tax) labelled Private, private bodies with
"Tamil Nadu" in their name labelled State, and mix-ups between related departments. One cell member (CELL-2)
accounts for most of it. **45 real State cases were labelled Private or Central.** Details, evidence and what we
changed: [docs/data_findings.md](docs/data_findings.md).

## How it works

```
PDF ──► pypdf text ──► cause-title parser ──► respondents, relief, court, case type
                                   │
            ┌──────────────────────┴───────────────────────┐
            ▼                                              ▼
  Rules (ccms/knowledge.py)                    Subject model (ccms/model.py)
  each respondent → State / Central /          TF-IDF + logistic regression over
  Private + department, via a gazetteer        relief, prayer, affidavit
  and an alias table of department names       (petitioner's personal lines removed)
            │                                              │
            └──────────────► referee (ccms/classify.py) ◄──┘
                party:  any State respondent → State; else any Union body → Central; else Private
                dept:   first State respondent's department; if it names none
                        (e.g. only the District Collector), the subject decides
                confidence + needs_review when the two readers disagree, the subject is
                unfamiliar, the PDF has no text, or a non-State answer still looks like a State matter
```

Risk is asymmetric. Calling a State case "Private" means no officer hears of it. So a scanned or unreadable PDF
defaults to **State + needs_review**, and any non-State answer the model thinks could be State is flagged.

## Where documents go and which model

* The PDF goes only to this service (Vercel serverless function, Python). It is processed **in memory** and
  discarded. Nothing is written to disk, nothing about the content is logged, responses are `Cache-Control: no-store`.
* **No external AI service is called.** The model is open-source scikit-learn (TF-IDF + logistic regression), trained
  here, exported to JSON and executed by a short pure-Python module (`ccms/model.py`, checked against scikit-learn by
  `tests/test_model_parity.py`). The service needs only `fastapi`, `python-multipart` and `pypdf`.
* Why not an LLM: the documents carry Aadhaar and phone numbers, so they should not go to a third party. The task is
  narrow and structured, and a small model plus explicit rules is fast, free to run, deterministic and explainable.
  For production inside a government data centre, an open-weights LLM (e.g. Llama or Qwen served locally) could be added for
  the flagged cases only.

## Run it yourself

```bash
python -m venv .venv && .venv/bin/pip install -r requirements-train.txt
.venv/bin/uvicorn app:app --port 8000          # web page at http://localhost:8000
```

Rebuild everything from the data pack (`ccms-ai-case-study/` from the case study zip):

```bash
.venv/bin/python training/parse_all.py ccms-ai-case-study/petitions work/parsed.json
.venv/bin/python training/clean_labels.py ccms-ai-case-study work/parsed.json
.venv/bin/python training/train.py work/parsed.json
.venv/bin/python training/evaluate.py work/parsed.json
CCMS_DATA=ccms-ai-case-study .venv/bin/pytest -q
```

Deploy: `vercel deploy --prod` (Vercel's FastAPI runtime picks up `app.py`).

## Layout

| path | what |
|---|---|
| `app.py`, `ccms/app.py` | web service: upload page + `/api/classify` |
| `ccms/parse.py` | PDF → text → respondents, relief, court, case type |
| `ccms/knowledge.py` | the 38 departments, old names/aliases, State/Central/Private gazetteer, subject lexicon |
| `ccms/features.py`, `ccms/model.py` | model input (PII removed) and pure-Python inference |
| `ccms/classify.py` | the referee: party, department, confidence, evidence, review flags |
| `static/index.html` | officer page: multi-file upload, review filter, explanation, CSV export |
| `model/model.json` | trained model |
| `training/` | label cleaning, training, evaluation |
| `data/labels_clean.csv`, `data/manual_corrections.csv` | corrected labels with a reason for every change |
| `docs/` | data findings, evaluation, Loom script |

Everything here is synthetic. It is not connected to the real CCMS or any court system.
