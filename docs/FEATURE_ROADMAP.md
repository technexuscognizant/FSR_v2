# Phase 2 — What We Build Next

Two developers, one repo.
**Person A** — backend engine · **Person B** — frontend and UI

---

## Why these features

Our problem statement says:

> *"Generate, populate, and review financial statement **planning analytics**
> (YoY trends, vertical/horizontal analysis)…"*

We built the **review** half. We have not built the **analytics** half at all.
That is a missing requirement, not a bonus. It comes first.

**The three must-haves:**

1. **Analytics** — ratios and common-size analysis for the loaded company
2. **Year-wise comparison** — FY2024 vs FY2025 vs FY2026, same company
3. **UI redesign** — enterprise-grade, calm, uncluttered

No other company is involved. The user loads one bank and studies it.

---

## Step 0 — 30 minutes, before anything else

Every endpoint currently lands in `backend/api/main.py`; every UI helper lands
in `frontend/ui.py`. Two people editing those two files for a week means
constant merge conflicts on the files that must never break.

Split them once. One person does it, pushes, both pull:

```
backend/api/
├── main.py              -> shrinks to ~40 lines, then FROZEN
└── routers/
    ├── core.py          -> the existing endpoints
    ├── analytics.py     -> Person A owns this file
    └── assistant.py     -> Person B owns this file
```

After this, each person adds endpoints only to their own router file.
Same rule on the frontend: one page file per person.

---

## Feature 1 — Analytics

**Person A** · `backend/analytics/planning.py`

**Vertical analysis (common-size).** Every income statement line as a
percentage of total income; every balance sheet line as a percentage of total
assets. This is what lets FY2024 and FY2026 be compared even though the bank
is a different size in each.

**Key ratios recomputed.** Margin, cost-to-income, return on assets, return on
equity, credit cost. The logic already exists inside the peer module — move it
so a single company can use it.

**Trend direction.** For each ratio: improving, flat, or worsening.

Endpoint: `GET /analytics/{session_id}`

---

## Feature 2 — Year-wise comparison

**Person A** · same module, same endpoint

**Horizontal analysis.** Every line item, every year, with absolute change and
percentage change against the prior year.

**Variance flagging.** Any line moving more than a set threshold (start at
15%) is flagged for explanation.

This is the part that matters. An auditor does not read sixty rows — they read
the six that moved. A table is data entry; flagging what moved is analysis.

---

## Feature 3 — UI redesign

**Person B** · `frontend/`

Enterprise-grade means **calm and uncluttered**, not decorated. Banking
software is quiet. Aim for something that looks like it belongs on an
auditor's desk.

**Layout**
- One clear action per screen; no page does two jobs
- Generous white space; let the numbers breathe
- Findings grouped by category, collapsed by default, opened when they matter

**Colour** — restrained, and only ever meaningful
- Navy for structure and headers
- Green / amber / red used *exclusively* for pass / warn / fail
- Never colour something just to brighten it. If a colour does not carry
  information, remove it.

**Typography**
- One font. Tabular figures so digits line up in columns.
- Right-align every number. Left-align every label. No exceptions.

**Charts** — four that each answer a question, not twelve that decorate
- Common-size stacked bars — cost structure as a share of income, by year
- Year-on-year change, with flagged movers highlighted
- **Profit bridge** — a waterfall from FY2025 profit to FY2026 profit showing
  what caused the change: income up, costs up, provisions down
- Ratio trend lines across the three years

The profit bridge is the one worth building carefully. It answers "why did
profit change" in a single picture.

**Small things that read as professional**
- Every number carries its unit (₹ Cr) once per table, not per cell
- A status summary strip at the top of every page
- Loading states that say what is happening ("Running 91 checks…")
- Empty states that tell the user what to do next

---

## Feature 4 — Assistant (build if time allows)

**Person B** · `backend/assistant/` + own page

A chat box answering questions about the loaded company and its findings.

**The rule that makes it defensible:** the assistant receives the review report
and the statement figures as context, and answers **only** from them. It never
calculates. If the answer is not in the data, it says so.

Reuse what already exists in `backend/llm.py` — JSON mode, temperature 0, the
**number guard**, and the template fallback that keeps it working with no API
key.

Every team will add a chatbot. Almost none can answer *"how do you know it
isn't making up numbers?"* We can — by showing the guard catch a fabricated
figure.

---

## Optional extras

Pick at most two.

**Materiality threshold.** Let the user set a threshold as a percentage of
total assets or profit instead of the fixed ₹2 crore. This is how real
auditors decide what is worth raising, and a slider demos beautifully.

**Suggested corrections.** For a failed check, solve for the value that would
make it pass: *"if Total assets were 756,110 the balance sheet would balance."*
About forty lines. Phrase it as a suggestion — the tool cannot know which of
two numbers is wrong.

**Re-review.** Upload a corrected file, show *"10 of 12 findings resolved."*

**Sample template download.** A blank workbook in the correct layout so a judge
can enter their own numbers and upload.

---

## Schedule

| Day | Person A | Person B |
|---|---|---|
| 1 | Step 0 split, then analytics engine | Pull split; UI shell and design pass |
| 2 | Year-wise comparison, variance flags | Findings screen redesign |
| 3 | Endpoint and tests | Analytics dashboard |
| 4 | Optional feature | Profit bridge chart |
| 5 | Integration | Assistant, if time |
| 6 | Demo rehearsal | Demo rehearsal |

Integrate at the end of every day, not the end of the week.

---

## Rules that avoid merge conflicts

1. **One owner per file.** Need a change in someone else's file? Ask them.
2. **`main.py` is frozen** after Step 0.
3. **One test file each** — `tests/test_planning.py`, `tests/test_assistant.py`.
4. **Branch per feature**, not per person. Short branches merge cleanly.
5. **Pull `main` every morning.**
6. **Tests pass before any PR.** We are at 101 passing. That only goes up.

---

## About peer comparison

Already built and working, so leave it in — but it is not the story. A bank
auditor reviews one bank.

Keep it as the last page, described in one line: *"the engine can also
benchmark two entities, which matters for group audits across subsidiaries."*
That makes it a deliberate capability rather than the headline.

---

## What actually wins this

Not the number of features. Three things:

**The tolerance story.** Anyone can flag a difference. Explaining why ₹1 crore
is a warning and ₹2,300 crore is a failure is what separates software from a
script.

**The number guard.** When asked whether the AI invents figures, do not argue
— show it being caught.

**The clean file.** Every team demos finding errors. Uploading a clean file and
showing 86 checks pass with zero false alarms proves the tool is usable. A
reviewer that cries wolf gets ignored.

Build fewer features. Be able to explain every line of all of them.
