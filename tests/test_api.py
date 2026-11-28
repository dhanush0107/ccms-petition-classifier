"""API contract + edge cases. Run: pytest -q
Real petitions are used when the data pack is available (CCMS_DATA env var or
~/ccms-data/extracted/ccms-ai-case-study); synthetic PDFs are generated with PyMuPDF.
"""
import csv
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ccms.app import app  # noqa: E402
from ccms.knowledge import DEPARTMENT_SET  # noqa: E402

client = TestClient(app)
PACK = Path(os.environ.get("CCMS_DATA", Path.home() / "ccms-data/extracted/ccms-ai-case-study"))
KEYS = {"party", "department", "confidence", "needs_review", "evidence", "reason"}


def pdf_from_text(text: str) -> bytes:
    fitz = pytest.importorskip("pymupdf")
    doc = fitz.open()
    for chunk in text.split("\f"):
        page = doc.new_page()
        page.insert_textbox(fitz.Rect(50, 50, 545, 800), chunk, fontsize=10)
    return doc.tobytes()


def post(data: bytes, name="p.pdf", ctype="application/pdf", **params):
    return client.post("/api/classify", files={"file": (name, data, ctype)}, params=params)


def check_contract(j):
    assert set(j) == KEYS
    assert j["party"] in {"State", "Central", "Private"}
    assert (j["department"] is None) == (j["party"] != "State") or j["confidence"] == 0
    assert j["department"] is None or j["department"] in DEPARTMENT_SET
    assert 0.0 <= j["confidence"] <= 1.0
    assert isinstance(j["needs_review"], bool)
    assert isinstance(j["evidence"], str) and isinstance(j["reason"], str)


def test_health_and_page():
    assert client.get("/api/health").json()["status"] == "ok"
    r = client.get("/")
    assert r.status_code == 200 and "CCMS" in r.text


def test_missing_file():
    r = client.post("/api/classify")
    assert r.status_code == 400 and "error" in r.json()


def test_empty_file():
    assert post(b"").status_code == 400


def test_not_a_pdf():
    r = post(b"hello, I am a text file", name="x.txt", ctype="text/plain")
    assert r.status_code == 415


def test_scanned_pdf_is_flagged_and_defaults_to_state():
    fitz = pytest.importorskip("pymupdf")
    doc = fitz.open()
    page = doc.new_page()
    page.draw_rect(fitz.Rect(50, 50, 300, 300), fill=(0.5, 0.5, 0.5))  # image-like, no text
    j = post(doc.tobytes()).json()
    check_contract(j)
    assert j["party"] == "State" and j["needs_review"] is True and j["confidence"] == 0.0


def test_other_layout_versus_and_unnumbered():
    text = ("IN THE HIGH COURT OF JUDICATURE AT MADRAS\nW.P. No. ____ of 2026\n"
            "R. Kumar, S/o. Raman, aged about 40 years ... Petitioner\nVersus\n"
            "The Principal Secretary to Government, Revenue Department, Secretariat, Chennai 600 009.\n"
            "... Respondent\nthe petitioner prays that this Hon'ble Court may be pleased to issue a Writ of Mandamus "
            "directing the respondent to grant patta for the house-site and pass such further orders.")
    j = post(pdf_from_text(text)).json()
    check_contract(j)
    assert j["party"] == "State" and j["department"] == "Revenue and Disaster Management"


def test_tamil_nadu_named_private_body_is_private():
    text = ("IN THE HIGH COURT OF JUDICATURE AT MADRAS\nW.P. No. ____ of 2026\n1. A. Mani ... Petitioner\n-Vs-\n"
            "1. The Tamil Nadu Cricket Association, rep. by its Secretary, Chepauk, Chennai.\n... Respondents\n"
            "the petitioner prays that this Hon'ble Court may be pleased to issue a Writ of Mandamus or any other "
            "appropriate writ, order or direction to conduct fresh selection trials for the under-19 team, and pass such further")
    j = post(pdf_from_text(text)).json()
    check_contract(j)
    assert j["party"] == "Private" and j["department"] is None


def test_proforma_union_of_india_is_state():
    text = ("IN THE HIGH COURT OF JUDICATURE AT MADRAS\nW.P. No. ____ of 2026\n1. B. Devi ... Petitioner\n-Vs-\n"
            "1. Union of India, rep. by its Secretary, Ministry of Rural Development, New Delhi.\n"
            "2. The Additional Chief Secretary to Government, Social Welfare & Women Empowerment Department, Secretariat, Chennai.\n"
            "... Respondents\nthe petitioner prays that this Hon'ble Court may be pleased to issue a Writ of Mandamus or any other "
            "appropriate writ, order or direction to release the arrears of salary of the petitioner, a noon meal organiser, and pass such further")
    j = post(pdf_from_text(text)).json()
    check_contract(j)
    assert j["party"] == "State" and j["department"] == "Social Welfare and Women Empowerment"


def test_detail_flag_adds_explanation():
    text = ("IN THE HIGH COURT OF JUDICATURE AT MADRAS\n1. X ... Petitioner\n-Vs-\n1. Life Insurance Corporation of India, "
            "rep. by its Senior Divisional Manager, Madurai.\n... Respondents\nprays that this Court may issue a direction to "
            "settle the death claim under the policy of the petitioner's husband and pass such further")
    j = post(pdf_from_text(text), detail="true").json()
    assert j["party"] == "Central" and "respondents" in j and j["respondents"][0]["sector"] == "Central"


@pytest.mark.skipif(not (PACK / "labels.csv").exists(), reason="data pack not available")
def test_real_petitions_sample():
    clean = {r["file"]: r for r in csv.DictReader(open(ROOT / "data" / "labels_clean.csv"))}
    files = sorted(clean)[::25]
    for f in files:
        j = post((PACK / "petitions" / f).read_bytes(), name=f).json()
        check_contract(j)
        assert j["party"] == clean[f]["party"], f
        if j["party"] == "State":
            assert j["department"] == clean[f]["department"], f
