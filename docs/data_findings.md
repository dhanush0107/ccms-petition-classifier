# What the data showed, and what we changed because of it

Data pack: 1,500 petition PDFs, `labels.csv`, `departments.csv` (38 departments). All synthetic.

## 1. The PDFs are clean, and the cause title carries the answer

* All 1,500 are text PDFs (no scans, no Tamil text), 5–7 pages: index, petition, affidavit, annexures, vakalat.
* Every petition has a cause title: numbered respondents between `-Vs-` and `... Respondents`, then a prayer
  (`prays that ... direction to <relief>`). Writ petitions, writ appeals and contempt petitions, Principal Seat and
  Madurai Bench.
* There are only **149 distinct reliefs** once place names are masked (e.g. "release water from the *X* tank for the samba crop").
* The PDFs contain the petitioner's Aadhaar and mobile numbers. **Change:** the model never sees petitioner lines
  (`ccms/features.py` strips them), and the service keeps nothing.

## 2. `labels.csv` is noisy — 154 of 1,500 labels (10.3 %) had to be corrected

We grouped petitions that ask for the same relief. Identical facts should get the same answer, so a label that
disagrees with its group's clear majority is suspect. Reading each one, every minority label was contradicted by
the petition itself (for example it named a different department than the one in the respondent list).

| Problem | Cases | Example |
|---|---|---|
| **Renamed departments** in labels (`Revenue`, `Agriculture`, `Labour and Employment`, `Personnel and Administrative Reforms`, `Social Welfare and Nutritious Meal Programme`, `Backward Classes, Most Backward Classes…`, `Industries`). None are in `departments.csv`. All were recorded before 27 Jun 2026, so a renaming took effect mid-year. | 43 | `B11-0055` labelled "Revenue" |
| **"Industries" was split**: quarry/mining cases now belong to Natural Resources, SIPCOT/industrial plots to Industries, Investment Promotion and Commerce. A plain rename would be wrong. | 7 | `B19-0018` quarry lease → Natural Resources |
| **Union of India named as a proforma R1** on a State subject, labelled Central. The State must still file the counter. | 30 | `B91-0001` noon-meal organiser's salary: R1 Union of India, R2 Social Welfare Dept. The identical petition `B27-0001` is labelled State. |
| **Central bodies labelled Private** (LIC, Indian Oil, Income Tax, EPFO, Passport Office, Central University, SBI, Railways) | 19 | `B90-0007` Railways compassionate appointment |
| **Private bodies with "Tamil Nadu" in the name labelled State** (Tamil Nadu Mercantile Bank, Tamil Nadu Cricket Association, Tamil Nadu Hotels Association) | 9 | `B34-0012` association membership |
| **State cases labelled Private** because a private person is R1 | 15 | `B90-0004` pension case against the HRM Department |
| **Wrong department among related ones**: HRM vs Finance, School vs Higher Education, MAWS vs Housing, Energy vs Public Works | ~25 | `B03-0001` names the Housing and Urban Development Dept., labelled MAWS |
| **State, but no department** (`B99-*`) | 9 | `B99-0004` GST assessment → Commercial Taxes and Registration |

**The errors are concentrated:** CELL-2 got 18.4 % wrong, CELL-1 5.6 %, CELL-3 5.0 %, AUTO 0 % (AUTO only handled
easy cases). **45 genuine State cases were labelled Private or Central.** In real life those are cases no State officer
hears about, which is exactly the WP No. 47321 story.

Other oddities: 41 labels are dated after today (up to 15 Dec 2026), so the timestamps can't be trusted. No label is dated before its filing date.

**Change:** `training/clean_labels.py` rebuilds `data/labels_clean.csv` with every change and its reason
(43 renames, 109 relief-group corrections, 3 manual corrections in `data/manual_corrections.csv`). The model is
trained and evaluated on the cleaned labels. Against the raw labels our answers agree 89.7 %. The difference is the
noise above.

## 3. What actually decides the answer

On the cleaned labels:

* **Party**: if any respondent is a State body, the case is **State**. Otherwise, if any is a Union body, it is
  **Central**. Otherwise it is **Private**. This holds for 1,500 / 1,500. A State respondent is never a mere formality here, and a
  Central respondent next to a State one is a proforma party.
* **Department = the first State respondent's department.** It is correct every time that respondent shows one:
  643/643 when the department is named ("Secretary to Government, X Department"), 79/79 for State bodies (TNPCB →
  Environment, TWAD → MAWS, TASMAC → Home…), 131/131 for offices (Tahsildar → Revenue, Sub Registrar → CT&R…).
* **Later respondents are often distractors.** A District Educational Officer added to a quarry case, a Health officer
  added to a tank-water case. Their department hint is wrong 327 times out of 534. **Change:** we ignore them for the
  department.
* **69 petitions sue only a general officer** (usually the District Collector). There the department has to come from
  the subject of the relief: quarry → Natural Resources, ration card → Co-operation, hostel for SC students →
  Adi Dravidar Welfare. **Change:** a subject-matter model plus a readable subject lexicon (`ccms/knowledge.py`).
* **Names mislead.** "Tamil Nadu" in a name does not make a body State, and "Central University of Tamil Nadu" or
  "State Bank of India" are Union bodies. **Change:** a gazetteer that checks Union bodies first, then named State
  bodies, then private markers (M/s., Ltd., Association, Trust…), then State offices.
* **Petitions still use old department names** ("Revenue Department", "Environment and Forests", `&` for `and`, "Dept.").
  **Change:** an alias table maps every variant to the exact name in `departments.csv`.
