# FoodIQ Milestone 1: Pre-launch Audit of Phases 11–17

Date: 2026-12-01 · Schema `p18b_swiggy_consolidated_adj_revenue`

**Result: PASS for data integrity, with three documented limitations that do not produce misleading results.**

- No critical financial-data defect remains open.
- Every Swiggy value is either confirmed on a source page or excluded from analysis.
- Every structural-break candidate has been reviewed against the letters.
- Every source conflict has a written resolution.
- A database rebuilt from scratch now matches the live database observation for observation.

What remains is missing source material, not a defect:

- Two break candidates cannot be settled because the quarter's letter is not in the archive.
- Eight Swiggy quick-commerce NOV values were never published in rupees, so they stay excluded.
- The going-out NOV definition stays partial because Eternal never states how its discounts are netted.

Supporting files:

| File | Contents |
|---|---|
| `data/source_evidence/swiggy_verification_register.csv` | One row per Swiggy observation with its verification method |
| `data/source_evidence/swiggy_correction_register.csv` | Lineage and observation-type corrections, with the supporting text |
| `data/source_evidence/swiggy_added_observations.csv` | Printed values that had never been captured |
| `data/source_evidence/break_candidate_reviews.csv` | One review per automated break candidate |
| `data/source_evidence/source_conflict_resolutions.csv` | One resolution per source conflict |
| `backend/alembic/versions/p18a_milestone1_integrity.py`, `p18b_swiggy_consolidated_adj_revenue.py` | Reversible migrations. Each was tested upgrade → downgrade → upgrade on a copy. Backups: `archive/phase11_pre_correction_20261201/foodiq_pre_p18a.db` and `foodiq_pre_p18b.db` |
| `backend/tests/test_milestone1_integrity.py` | 12 regression tests, including a full rebuild from scratch |

## 1. Reconciliation of the Phases 12–17 report

The figures were re-counted from the live database and the repository before any change was made.

| Claim (1 Dec report) | Found before Milestone 1 | After Milestone 1 |
|---|---|---|
| 66 metric contracts | 66 | 66 |
| 15 comparability dimensions | 15 (`registry/services.py`, dimensions 1–15 plus reviewed rule and adjustment) | 15 |
| 7 source-verified structural breaks | 7 | 8 (adds SB-SWIGGY-PI-PORTFOLIO) |
| 22 break candidates | 22, all unreviewed | 22 reviewed: 6 linked to a verified break, 14 rejected, 2 need further evidence |
| 18 management commitments | 18 (plus 26 legacy records, excluded) | unchanged |
| 14 source PDFs | 14, all matched by checksum | 14 |
| 513 physical / 509 indexed pages | 513 / 509, with the gap unexplained | 513 / 509, gap identified (section G) |
| 570 observations | 570 | 576 (6 printed values added) |
| 560 verified / 10 unverified | 560 / 10 | 568 / 8 |
| 27 corrections | 27 Eternal value corrections | 27 Eternal value corrections, plus 9 Swiggy lineage/type corrections (no value changed) |
| 9 open source conflicts | 9, none with a recorded resolution | 9 documented; 1 partly resolved (SC-008) |
| 246 passing tests | 246 | 258 |

**Correction to the earlier report.** The Phase 11 claim that "312 of 400 Swiggy values were found in the cited page text" came from a loose substring search. Two problems surfaced when it was redone row by row:

- That search could match a bare "7" anywhere on a page.
- It accepted Q1FY26 platform frequency 4.13 because 4.13 and 4.18 differ by only 0.05. The cited page actually prints 4.18.

The row-aware check below replaces it.

## 2. Issue-by-issue results

### A. Swiggy source verification

- **Original condition:** 88 of 400 values were not individually re-verified.
- **Evidence inspected:** every Swiggy observation was checked against its cited page in two ways.
  - *Text tables.* `scripts/milestone1/swiggy_row_verify.py` reads the quarter header and the metric's row, then compares the value in the observation's own quarter column at the page's printed precision.
  - *Charts.* All 18 chart pages (pages 6–8 of the six letters) were rendered with PyMuPDF and every chart label read visually: segment GOV, adjusted revenue, contribution margin and adjusted EBITDA margin.
- **Results (406 observations):**

| Method | Count |
|---|---|
| Exact match on a text table row | 270 |
| Visual match on a chart | 120 |
| Exact match in a highlights sentence | 8 |
| Unverified seeds, excluded from analysis | 8 |

- **Findings:** seven stored values were correct but cited the wrong page.
  - Four quick-commerce order counts (67.8, 73.2, 88.6, 92.4 million) cited the Q1FY26 letter, which prints them rounded (68, 73, 89, 92). The one-decimal figures appear in the Q2FY26 letter, p.7.
  - Three platform figures are later company restatements:
    - Q1FY26 frequency 4.13 (originally printed 4.18)
    - Q1FY27 frequency 3.92 (originally 3.87)
    - Q1FY27 MTU 26.2 (originally 27.5)
- **Fix applied:**
  - Lineage moved to the page that prints the stored value (CORR-SWIGGY-001…007). No value was changed and the raw extraction is preserved.
  - Every change has a `data_quality_flags` audit row holding the previous state.
- **Remaining limitation:**
  - Chart values were read visually, because the PDFs carry no text for chart labels.
  - Unverified observations (`MANAGEMENT_ESTIMATE`) remain excluded from every analytical table.
- **Verification:** `test_every_swiggy_value_is_verified_on_its_cited_page_or_excluded` re-checks all 406 observations on every test run.

### B. Swiggy quick-commerce NOV (INR crore)

- **Original condition:** 10 seed values, unverified and excluded.
- **Findings:**
  - Q1FY27 (₹5,817 Cr) and Q2FY27 (₹6,594 Cr) are printed in the quarter highlights (SWIGGY-Q1FY27-P04, SWIGGY-Q2FY27-P04). Both are now `REPORTED` (CORR-SWIGGY-008/009).
  - For Q1FY25 to Q4FY26 no rupee figure is printed in any archived letter. Each seed equals GOV × the rounded NOV % of GOV, so they are approximations, not disclosures. They stay excluded.
- **Downstream impact:** RULE-QCOMM-NOV was rated `ADJUSTED` but named no real adjustment. It is now `DIRECTIONAL`.
  - Both companies net discounts from GOV.
  - Neither company itemises the discount components.
  - Eternal's definition comes from management Q&A rather than its glossary.

### C. Swiggy consolidated Adjusted Revenue

- **Original condition:** the metric was defined but had no observations.
- **Finding:** the value is printed in the highlights of all six letters:

| Quarter | Consolidated Adjusted Revenue (₹ Cr) |
|---|---|
| Q1FY26 | 5,308 |
| Q2FY26 | 5,911 |
| Q3FY26 | 6,431 |
| Q4FY26 | 6,665 |
| Q1FY27 | 7,112 |
| Q2FY27 | 7,909 |

- **Validation:** each value equals Food + Quick commerce + Out-of-home + Platform Innovations adjusted revenue + Supply-chain revenue, within ₹1 Cr.
- **Fix applied:** the six values were ingested as `REPORTED` (p18b) and the contract is now `ACTIVE`.
- **Remaining limitation:** FY25 quarters are not printed. They show as unavailable and are not derived from growth rates or substituted with another revenue measure.

### D. Partial Eternal NOV definitions

- **Finding:** two sources state Eternal's netting rule.
  - The CFO's answer at ETERNAL-Q2FY26-P10: "NOV = GOV less discounts". It is given while explaining the GOV–NOV divergence "in both our food delivery and quick commerce businesses".
  - ETERNAL-Q1FY26-P06, which links the food-delivery gap to restaurant-funded discounts.
- **Fix applied:** ETERNAL.FOOD.NOV and ETERNAL.QC.NOV are now `ACTIVE` and cite that page. Their notes record that the rule comes from management Q&A and that discount components are not itemised.
- **Remaining limitation:** ETERNAL.GOING_OUT.NOV stays `DEFINITION_PARTIAL`. The corpus never says how discounts are netted for dining-out bills or ticketing.

### E. Structural-break candidates

All 22 candidates were reviewed against the letters, with an excerpt located on the cited page for each. The full record is in `break_candidate_reviews.csv`.

| Outcome | Count | Examples |
|---|---|---|
| Linked to a verified break | 6 | Going-out Q2FY25 and Q3FY25 (ticketing acquisition; Q3FY25 like-for-like growth was 15% QoQ against 35% reported); Hyperpure Q2FY26 (scope change); Platform Innovations Q1FY27 and Q2FY27 revenue and Q1FY27 EBITDA (new break SB-SWIGGY-PI-PORTFOLIO) |
| Rejected: operating movement or small base | 14 | Blinkit losses during store expansion (Q3FY25-P04), its return to profit (Q4FY26-P07, Q1FY27-P04, Q2FY27-P07), Going-out investment (Q3FY26-P05), moves of ₹3–5 Cr on bases of ₹1–6 Cr |
| Requires further evidence | 2 | Eternal Going-out Q4FY25 and Swiggy Platform Innovations EBITDA Q4FY25. In both cases that quarter's letter is not in the archive |

**New verified break.** SB-SWIGGY-PI-PORTFOLIO is supported by the segment notes from Q3FY26-P31 to Q2FY27-P32: the verticals listed in Platform Innovations change from quarter to quarter. Its materiality is MEDIUM, so period-on-period changes are directional.

**Engine change.** Only curated, source-verified breaks now restrict comparisons and variance. Before this change, any non-`CANDIDATE` status counted as a break, which would have let a rejected candidate block a calculation.

### F. Legacy management commitments

- All 26 legacy records remain `INSUFFICIENT_EVIDENCE` with verification status `LEGACY_QUOTE_NOT_LOCATED`.
- They are excluded from the identified, evaluable and delivered counts. A test checks this.
- They are kept, not deleted, because the directive forbids deleting historical records.

### G. Source coverage (513 vs 509 pages)

- **Finding:** the four unindexed pages are page 1 of the Swiggy Q1FY26, Q4FY26, Q1FY27 and Q2FY27 letters.
- **Evidence:** each is an image-only cover with no text layer and no financial content. All four were rendered and inspected.
- **Status:** intentionally not indexed. A test fixes the set, so any other gap would fail.

### H. Source conflicts

Each conflict now records the affected observations, a resolution status, a written rationale and a review date. The new columns were added by migration and the content comes from `source_conflict_resolutions.csv`.

| Conflict | Resolution |
|---|---|
| SC-001, SC-002, SC-003 | Later company series kept, original value recorded. Analyses should disclose the revision |
| SC-004 | Not disclosed by the company (food and out-of-home NOV) |
| SC-005 | Separate contracts for B2C and consolidated scope |
| SC-006 | Handled by structural break SB-SWIGGY-LYNKS |
| SC-007 | Different measures (monthly break-even vs quarterly average) |
| SC-008 | Partly resolved (section B) |
| SC-009 | Duplicate of SC-003 |

One conflict remains open (SC-008), and the Data Status panel now shows "Open source conflicts: 1 of 9".

## 3. Other defects found and fixed

| Defect | Impact | Fix |
|---|---|---|
| A database rebuilt from scratch lost the Eternal correction audit trail (57 flags, `CORRECTED` status and the raw extraction) because only the migration wrote it | A rebuilt database would have shown 0 corrections and fake raw values | `replay_eternal_corrections()` runs in Eternal ingestion. A test rebuilds from scratch and compares every observation, flag, break, conflict and commitment count with the live database: identical |
| The browser kept an old `app.js` after an update, because static files were served without revalidation headers | Users could run stale logic against a newer API | Static files and the index page are served with `Cache-Control: no-cache` (ETag revalidation) |
| The Data Status panel did not show unverified values or open conflicts | Data-quality limits were not visible to users | Two rows added, both computed from the database |

## 4. Verification

- **Automated suite:** 258 passed, 0 failed, run on a disposable copy. This includes the rebuild-from-scratch test.
- **Migrations:** p18a and p18b were each run upgrade → downgrade → upgrade on a copy. Downgrade restored observations, flags, rules and columns exactly.
- **Browser (built-in, `http://127.0.0.1:8000`):**
  - The Definition Drift filters return 8 source-verified breaks, 6 linked, 14 rejected and 2 needing evidence.
  - The Evidence Explorer shows 1 open conflict.
  - The Data Status panel shows "Unverified (excluded): 8" and "Open source conflicts: 1 of 9".
  - The registry shows SWIGGY.QC.NOV with its two reported quarters.
  - No console errors.

## 5. Downstream effects for Milestones 2–9

- Claim audits (Phase 18) can now verify Swiggy consolidated adjusted revenue and Q1FY27–Q2FY27 quick-commerce NOV claims.
- Any claim built on earlier Swiggy NOV in rupees returns "unsupported".
- Restated platform metrics (SC-001 to SC-003) must be reported with their revision note in reports (Phase 19).
