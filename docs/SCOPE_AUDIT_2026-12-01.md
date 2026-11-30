# Scope audit against the approved capabilities — 1 Dec 2026

Audit of the existing FoodIQ code, database and tests against the final product scope (historical,
verifiable comparability and intelligence only; no forecasting). Evidence is from the code at commit
`af73f19` and `data/foodiq.db`. Nothing has been changed or removed yet.

Legend: **Implemented** = works and is evidenced end to end · **Partial** = exists but incomplete,
inconsistent or not trustworthy yet · **Missing** = nothing usable.

## Summary

| # | Capability | Status | One-line reason |
|---|---|---|---|
| 1 | Metric registry & definition contracts | Partial | 85 definitions with units/denominators, but no versioning or validity dates; two naming schemes for Swiggy; 24 definitions have no source page; numerator never filled |
| 2 | Comparability engine | Partial | 4 tiers exist, but **three separate rule sets** disagree in size and location; one rule pairs Swiggy contribution margin with Eternal adjusted EBITDA as "adjusted-comparable" |
| 3 | Definition drift & structural breaks | Partial | 4 hand-written break records (Python + DB) and 9 source conflicts; no detection from the data or definitions |
| 4 | Evidence & data lineage | Partial | Every observation has a source page; but Eternal values are typed into code, "raw" OCR values are simulated, and PDFs cannot be opened from the app |
| 5 | Published claim audit | Missing | No table, data or endpoint |
| 6 | Historical performance & variance | Implemented, needs labelling | Decomposition, margin bridge, unit economics, gaps work; causal vs mathematical labelling inconsistent |
| 7 | Management commitments plan vs actual | Partial | Two disconnected sources: 26 commitments in Python (18 Swiggy + 8 Eternal) vs 18 Swiggy-only rows in DB with different status vocabularies |
| 8 | Research & decision reports | Implemented, contains forecasting | 9 report types with citation verification; scenario sections must go |
| 9 | AI validation benchmark | Missing (correctly deferred) | Depends on 2 being reliable |

## Detail and evidence

### 1. Metric registry — Partial
* `metric_definitions` (85 rows: Eternal 19, Swiggy 66) has `unit`, `denominator_formula`, `segment_scope`,
  `accounting_standard`, `source_reference_page_id`. `numerator_formula` is NULL for all 85.
* 24 Swiggy definitions have no source page. All 19 Eternal definitions cite the same page (`ETERNAL-April2025-P30`).
* No `version`, `valid_from` / `valid_to` columns; a definition change (e.g. Blinkit adjusted revenue after
  the 1P shift) is only described in free text.
* Swiggy has two ID schemes in the same table: `swiggy_gov_cr` style and `swiggy_Food Delivery GOV` style
  (with spaces). Segment-agnostic IDs such as `swiggy_gov_cr` hold several segments, so scope lives on the
  observation, not the definition.
* Missing values are stored as NULL — no substitution found (0 NULL values in observations means undisclosed
  metrics are simply absent rather than recorded as "unavailable").

### 2. Comparability engine — Partial
* `analytics/comparability_engine.py`: 11 rules in a Python dict, 4 tiers (DIRECTLY_COMPARABLE,
  COMPARABLE_WITH_ADJUSTMENT, DIRECTIONALLY_COMPARABLE, INCOMPARABLE). Used by `/competitive/comparability`.
* `services/governance_service.py`: its own hard-coded rules, used by `POST /comparability/evaluate`.
* `comparability_rules` table: 6 rules (tiers DIRECT / ADJUSTED / DIRECTIONAL / INCOMPARABLE).
* The tiers map one-to-one onto the approved verdicts (Comparable, Comparable after adjustment,
  Directional only, Blocked), but the three rule sets must become one.
* `RULE-PROFITABILITY-MARGINS` marks Swiggy contribution margin % vs Eternal food adjusted EBITDA (₹ crore)
  as ADJUSTED — different measure and unit; should be Blocked or re-paired.
* Verdict explanations exist as free text (`methodology_caveats`, `prohibited_operations`), not as
  structured definition differences with evidence pages.

### 3. Definition drift & structural breaks — Partial
* `analytics/structural_breaks.py` `MASTER_STRUCTURAL_BREAK_REGISTER`: 4 events with first/last affected
  quarter, before/after treatment, like-for-like method and source page — good content.
* Same 4 events also in `corporate_events` table. `source_conflicts` holds 9 Swiggy conflicts (restatements,
  scope changes) with "preserve both" resolutions.
* No detection: nothing compares definition versions or flags value discontinuities / restatements automatically.

### 4. Evidence & lineage — Partial
* All 570 observations carry `source_document_id` and `source_page_id`; `/observations/{id}/lineage` returns
  the chain. All 14 PDF hashes match `source_documents`.
* `raw_source_value` and `verified_value` columns exist (good design), but for Eternal the values come from
  `ingestion/ocr_validator.py COMPARATIVE_GROUND_TRUTH` (typed into code) and the "raw OCR" strings are
  simulated (`"g281"` etc.).
* `observation_type` uses REPORTED (558) / MANAGEMENT_ESTIMATE (10) / OCR_VERIFIED (2); `derived_metrics` is
  empty, so derived values are computed on the fly and never recorded. No "interpreted" or "unavailable" type.
* `source_documents.file_path` holds absolute paths to folders that no longer exist; there is no endpoint that
  serves a PDF page, so the UI evidence modal shows a document name and page number only.
* 285 of 509 source pages have extracted text.

### 5. Published claim audit — Missing
No data, table, endpoint or test.

### 6. Historical performance & variance — Implemented (needs labelling)
`decomposition`, `margin_bridge`, `unit_economics`, `network_productivity`, `competitive_gaps`,
`metric_reconciliation` all run against the observations and are covered by tests
(`test_analytics_engines`, `test_financial_identities`, `test_phase3_*`). `statistical_research` (10 studies,
BH-FDR, first differences) is historical and allowed, but describes lag-1 correlation as "x[t-1] predicting y[t]".
Front-end bug: Quant Research table crashes (`app.js:1026` reads `pearson_r`; API returns `pearson_r_level`).

### 7. Management commitments — Partial
* `analytics/credibility_engine.py MASTER_MANAGEMENT_COMMITMENTS`: 26 commitments (Swiggy 18, Eternal 8), each
  with verbatim quote, source doc and page, target period, outcome
  (PENDING 13, DELIVERED 8, NOT_OBJECTIVELY_MEASURABLE 3, PARTIALLY_DELIVERED 2). Serves `/credibility/*`.
* DB `management_guidance` / `guidance_outcomes` / `guidance_log`: 18 Swiggy-only rows with a different status
  vocabulary (truncated strings such as `MET_FOR_FY26_QUARTERS;_FY27_ONGO`). `guidance_scorer` reads these.
* Two sources must be reconciled into one, with sample sizes stated per company.

### 8. Reports — Implemented, contains forecasting
`report_engine.py`: 9 report types, citation verification (`/reports/{id}/verify`), exports to HTML/PDF/DOCX/CSV.
Imports `scenario_lab`; `scenario_analysis` section appears in 3 report types plus a dedicated
"Scenario Simulation & Sensitivity Analysis Report".

### 9. AI validation benchmark — Missing
Correctly deferred until capability 2 is reliable.

## Existing features that conflict with the no-forecasting rule (flagged, not removed)

| Feature | Where | Why it conflicts |
|---|---|---|
| Scenario Lab tab (AOV / stores / take-rate sliders, save scenario) | `index.html` tab-scenarios + overview card; `app.js` runScenarioSimulation | Projects future margin outcomes |
| Scenario simulation `forecast_quarters`, sensitivity matrix, breakeven, Monte Carlo | `analytics/scenario_lab.py`; `/scenarios/run, sensitivity, breakeven, monte-carlo, save, saved` | Forward simulation and probabilistic projection |
| Gap-closing model, "quarters to parity" | `analytics/scenario_model.py`; `/analytics/scenario-model` | Predicts when a target will be reached |
| "Predictive lead-lag engine" framing | `analytics/leading_indicator.py`; `/analytics/leading-indicator` | Hypothesis test itself is historical, but it is framed as prediction |
| Scenario report type and `scenario_analysis` section | `analytics/report_engine.py` | Puts projections into research outputs |
| Stored outputs | `saved_scenarios` table (54 rows); `data/processed/06_scenario_*.csv`, `scenario_extended.csv` | Forecast artefacts |
| Tests | ~70 scenario references across 5 test modules | Will need updating when the feature is removed |

Recommendation: retire these behind a documented removal (UI first, then routes, then modules), keep the
rows in `saved_scenarios` and the CSVs in `archive/` rather than deleting them, and keep the historical
part of `leading_indicator` only if it is re-labelled as a historical association study.

## Proposed plan (for approval)

Ordered so that each step makes the next one trustworthy. Each step ends with tests passing on an isolated DB.

**Step 0 — Safety rails (small).**
Tests run against a temporary copy of the DB; fix the Quant Research crash; store PDF paths relative to the repo.
*Accept when:* running pytest leaves `data/foodiq.db` byte-identical; Quant tab renders 10 studies without console errors.

**Step 1 — Remove forecasting.**
Remove the Scenario Lab UI, `/scenarios/*`, `/analytics/scenario-model`, scenario report type/sections; re-label
leading-indicator as historical association; archive scenario data instead of deleting it.
*Accept when:* no forecast endpoint or UI remains (grep check in a test); reports contain no scenario section;
remaining tests pass; removed items listed in a changelog.

**Step 2 — One comparability rule set (capability 2).**
Merge the three rule sets into the `comparability_rules` table with the four approved verdict names, each
rule carrying the definition difference, permitted adjustment and evidence page; one service used by both
endpoints; fix the CM-vs-EBITDA pairing.
*Accept when:* both endpoints return identical verdicts for every rule; every rule has a cited page; a test fails
if any metric pair with different units or denominators is not Blocked or Directional.

**Step 3 — Metric registry contracts (capability 1).**
Add version and validity dates via an Alembic migration; unify the two Swiggy ID schemes with an alias table
(old IDs keep working); fill the 24 missing source pages; record "unavailable" explicitly for undisclosed metrics.
*Accept when:* every observation resolves to exactly one definition version valid for its quarter; API contracts
unchanged (existing tests pass); migration is reversible.

**Step 4 — Real lineage for Eternal (capability 4).**
Re-extract Eternal annexure values from the archived page text/PDFs into `raw_source_value`, compare with the
current typed-in values, store corrections separately; add a PDF-page endpoint and link it from the evidence modal;
record derived values in `derived_metrics`.
*Accept when:* every Eternal observation has a raw value traceable to a page file; a reconciliation report lists
every mismatch; clicking evidence opens the actual PDF page.

**Step 5 — Definition drift and breaks from data (capability 3).**
Generate drift findings from definition versions + `source_conflicts` + restated observations; move the break
register into the DB; show affected periods on charts and comparisons.
*Accept when:* the Blinkit 1P change and Swiggy Lynks divestment are found from the data, not a hand list; any
comparison spanning a break returns the limitation.

**Step 6 — One commitment tracker (capability 7).**
Reconcile the 26 Python commitments with the 18 DB rows into the DB, one status vocabulary, evaluation period
and evidence per item, sample sizes per company.
*Accept when:* single source; counts by status shown with N; pending and non-measurable kept separate.

**Step 7 — Published claim audit (capability 5).**
Collect 20–30 public Eternal-vs-Swiggy comparisons (analyst notes, media), record claim, source, definitions used,
verdict from the engine and corrected interpretation.
*Accept when:* each claim reproducible from stored evidence; summary states the sample size and selection method.

**Step 8 — Variance labelling and reports (capabilities 6 and 8).**
Label every analytic output as mathematical decomposition vs management explanation; reports cite verdicts and
limitations from steps 2–7.

**Step 9 (optional) — AI validation benchmark.** Only after step 2 is stable.

## Decisions needed from RUT

1. Approve the plan and its order (or reorder).
2. Step 1: confirm removal of the Scenario Lab and gap-closing model, with their data archived rather than deleted.
3. Step 7: which sources count as "published comparisons" (broker research, financial media, company
   presentations), given some may be paywalled.
