# Loom script (2 min 30 s max, about 340 words)

Have open before recording: the live page https://ccms-classifier.vercel.app, three PDFs ready to drop
(`B91-0001.pdf`, `B90-0007.pdf`, `B19-0016.pdf`), and `docs/data_findings.md` in another tab.

---

**[0:00–0:15] Open on the live page. Drop the three PDFs.**

> This is a prototype for CCMS. An officer drops in a petition the day it's filed. It says whether the State must
> answer, which department files the counter, how sure it is, and the exact text it relied on.

**[0:15–0:55] Q1. What I found in the data. Show `data_findings.md`.**

> About one label in ten in labels.csv was wrong. Old department names like "Revenue" aren't in the 38-department
> list. Union of India is often a proforma first respondent on a State matter. Look at B91-0001, a noon-meal worker's
> salary, labelled Central, while the identical petition B27-0001 is labelled State. One cell member marked LIC,
> Railways and Income Tax as Private. "Tamil Nadu Cricket Association" was marked State. Altogether 45 real State
> cases were labelled Private or Central, which is exactly how an officer never hears of a case. So I cleaned the
> labels and logged a reason for every change. Then I learned the real rule: any State respondent means State, and
> the first State respondent names the department. Later respondents are often distractors.

**[0:55–1:25] Q2. What could go wrong. Click B19-0016, then the flagged example if available.**

> Every day there will be scans, odd layouts, new subjects, and petitions that sue only the District Collector. Then the
> department has to come from the subject. Here it reads "stone quarry", so Natural Resources. When the respondents and the
> subject disagree, or the subject is new, it marks "needs review". A scanned PDF defaults to State plus review,
> because missing a State case is the expensive mistake.

**[1:25–1:55] Q3. How the CCMS flow changes.**

> Today a case reaches CCMS only after Registry staff tag it by hand. With this, every filing is read the same day and
> routed straight to the department's nodal officer, with the evidence attached. People still decide every flagged
> case, cases that involve two departments, and any party or department the officer disputes. Their corrections
> become new training data.

**[1:55–2:25] Q4. Where documents go and which model.**

> The PDF goes only to this service. It's read in memory and discarded, nothing is stored, and no outside AI is
> called. Petitions carry Aadhaar and phone numbers, so that matters. The model is open-source: scikit-learn
> logistic regression on the relief and affidavit, plus explicit rules, all running in plain Python. It's fast, free,
> explainable, and on unseen subjects it asks a person instead of guessing.

**[2:25–2:30]**

> Code and evaluation are in the repo. Thank you.
