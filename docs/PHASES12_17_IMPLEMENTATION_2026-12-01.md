# FoodIQ Phases 12–17: Implementation Report and Acceptance Gates

Date: 2026-12-01
Schema revision: `p12a_research_registry` · Comparability rule set: `FIQ-CMP-2026.12.01`

**Overall result: CONDITIONAL PASS.** All six workstreams are built, wired into the UI and tested end to end in the browser. Phases 13 and 16 pass outright. Phases 12, 14, 15 and 17 have conditions. Those conditions come from gaps in the evidence (unverified Swiggy values, unreviewed break candidates, legacy commitments without a locatable quote), not from missing functionality. Section H lists them.

| Phase | Workstream | Gate |
|---|---|---|
| Pre-gate | Phase 11 integrity audit | CONDITIONAL PASS (carried forward; conditions listed in H) |
| 12 | Metric registry and definition contracts | CONDITIONAL PASS |
| 15 | Evidence and data lineage | CONDITIONAL PASS |
| 13 | Comparability engine | PASS |
| 14 | Definition drift and structural breaks | CONDITIONAL PASS |
| 16 | Historical performance and variance | PASS |
| 17 | Management commitments: plan vs actual | CONDITIONAL PASS |

Machine-readable registers are in `docs/registers/`. They are regenerated read-only from the live database by `python scripts/phase12_17/export_registers.py`.

---

## Pre-implementation gate

Phase 11 closed as CONDITIONAL PASS (`docs/PHASE11_INTEGRITY_AUDIT_2026-12-01.md`). All Eternal values were reconciled to the PDFs, and 27 corrections were applied by a reversible migration. Hard-coded dashboard values were removed. The directive allows work to continue on a conditional result when the conditions are documented and do not corrupt the new layers. The three carried conditions are:

1. 88 of 400 Swiggy values were not individually re-verified.
2. The Swiggy quick-commerce NOV seeds are unverified and excluded.
3. Swiggy consolidated adjusted revenue was never ingested.

Each condition is surfaced in the registry (status `UNVERIFIED` or `NO_OBSERVATIONS`) rather than hidden.

---

## A. Implementation report

### What was implemented (new)

| Phase | New components |
|---|---|
| 12 | `metric_contracts` and `metric_contract_versions` tables. 60 reported and 6 derived formula contracts (`backend/app/registry/contract_specs.py`), with definitions taken from the companies' own glossaries and cited to page. Registry validation (`validate_registry`). Registry workspace with search and contract detail (definition, numerator, denominator, formula, inputs, versions, source page). |
| 15 | Source resolution by checksum (`backend/app/registry/sources.py`). Full lineage chain per observation: PDF → physical page → extraction → raw value → correction(s) → stored value → contract. Lineage for derived values with each input traced. PDF served at the exact physical page (`/api/v1/evidence/documents/{id}/pdf#page=N`). Evidence coverage report. Evidence Explorer workspace replaces the old Sources tab. |
| 13 | A 15-dimension evaluation (`evaluate_comparison`) in which the weakest dimension sets the verdict. Reviewed-rule lookup. Evidence-backed adjustments (`EVIDENCE_ADJUSTMENTS`). Every evaluation is written to `comparability_evaluations` with the rule-set version. Comparability Workbench workspace with history. |
| 14 | `structural_breaks` table with 7 source-verified breaks, each carrying the exact excerpt from its page. 22 automated candidates (QoQ moves of 60% or more), marked `CANDIDATE` and kept separate from verified breaks. Breaks feed the comparability engine (dimension 9–11) and historical variance. Definition Drift workspace. |
| 16 | Historical series per contract. Period variance that refuses to compute across a HIGH-materiality break (`BLOCKED_BY_STRUCTURAL_BREAK`) and reports ratio changes in bps. Exact GOV decomposition into volume, value-per-order and interaction effects. Historical Analysis workspace with a chart that does not draw lines across gaps and marks breaks. |
| 17 | `commitments` table. 18 commitments with original wording verified on their cited pages, each with an evaluation rule, deadline and actual result. Seven-state status system. The evaluable denominator counts only Delivered, Partially delivered and Not delivered. The Management Commitments workspace replaces the old credibility scorecard. |

### What was extended or reused

- The governance rules (`governance_service.CORE_RULES`, 7 rules) and the analytics comparability registry (`RULE-COMP-001…013`) were reused as the reviewed-rule layer. They were not rewritten.
- The Phase 11 correction register and transcription CSV were reused as the correction step in lineage.
- The overview commitments widget, the decomposition MGMT KPI, the report engine's "Management Commitments" section and the statistical workbench's commitments question now read from the new register.
- Ingestion (`ingestion/runner.py`) now calls `seed_all` after `seed_rules`, so a clean rebuild reproduces the registers.

### What was modified

- `structural_breaks.py`: three unsupported figures were removed.
  - The District "118 points" inorganic contribution subtracted a consolidated 53% like-for-like figure from a segment growth of 171%, which is invalid.
  - The ₹2,048 Cr deal value is not in the archived disclosures.
  - The ₹200 Cr Lynks revenue reduction is also not in the archived disclosures.
  - All three are now `None`, with the source explained.
- `competitive_findings.py`: citation lookup is now keyed by segment, because it had cited the wrong Swiggy segment.
- `derived_value` rejects segments that belong to another company. Before this fix, a Swiggy segment could pull in Eternal inputs.

### What was not changed

- The archived forecasting code was not touched, and neither were the saved-scenario backups or retired endpoints (still 410).
- No observation values were changed in Phases 12–17.

### What remains incomplete or could not be verified

See section H.

---

## B. Architecture

```
source_documents ──< source_pages ──< metric_observations >── metric_contracts ──< metric_contract_versions
        │                                   │                       │
        │                       data_quality_flags (DQ-CORR)        ├── input_contracts (derived formulas)
        │                                                           │
        ├──< structural_breaks (evidence_page_id, affected_contracts, comparison_restrictions)
        ├──< commitments (source_page_id, target_contract_id, actual_observation_id, actual_source_page_id)
        └──  comparability_rules ──> comparability_evaluations (dimensions, verdict, rule-set version, inputs)
```

- **Metric registry.** Each contract binds one company and segment to one `observation_metric_id`. It records the unit, currency, numerator, denominator, formula, inclusion and exclusion rules, valid-from and valid-to dates, and the source page of its definition. Versions record definition changes (for example, Blinkit adjusted revenue v1 is marketplace revenue up to Q1FY26 and v2 is 1P from Q2FY26). Derived contracts list their input contracts and their behaviour when an input is missing (`RETURN_NULL`).
- **Comparability decision flow.**
  1. Resolve both contracts and periods.
  2. Score the 15 dimensions.
  3. Check verified breaks over the periods.
  4. Apply the reviewed rule. It can override dimensions 3 and 12 when they differ only in wording.
  5. Apply an evidence adjustment if one is registered. It recomputes inputs from the source and replaces the failing unit and denominator dimensions.
  6. The weakest dimension decides the verdict.
  7. Persist the result with explanation, permitted interpretation and prohibited operations.
  - A pair without a reviewed rule defaults to `DIRECTIONAL_ONLY`. Similar metric names are never treated as evidence of equivalence.
- **Definition drift.** A verified break names the contracts it affects, the periods affected, whether the company restated, and the restriction that applies. The comparability engine and historical variance both consume it. Candidates from automated detection never block anything until reviewed.
- **Evidence lineage.** It is computed on request from the observation row, page row, document checksum, correction register and Phase 11 DQ-CORR flags. Nothing is denormalised, so lineage cannot drift from the data.
- **Historical analytics.** Series and variance are read through contracts, so units and bases always come from the registry. Variance checks the break register first. Decomposition uses GOV per order derived from GOV and orders, so the identity holds exactly.
- **Management commitments.** Each record holds the verbatim statement, a target linked to a contract, a deadline, the actual observation and its source page. The status is computed by a rule (`>=`, `<=`, range, `ANNUALISE`, `NET_ADDITIONS`). A commitment whose deadline is in the future is `IN_PROGRESS`, never assessed early.

API: 18 read endpoints plus `POST /api/v1/workbench/evaluate`, all under `/api/v1` (`backend/app/api/v1/research.py`).

---

## C. Metric definition register

File: `docs/registers/metric_definition_register.csv` (66 rows) and `metric_definition_versions.csv` (69 rows).

| Status | Count |
|---|---|
| ACTIVE | 57 |
| DISCONTINUED (Eternal segment GOV after Q1FY26) | 4 |
| DEFINITION_PARTIAL | 3 |
| UNVERIFIED | 1 |
| NO_OBSERVATIONS | 1 |

Registry validation: 0 errors, 0 warnings, 5 review items.

**Unresolved definitions:**

- `ETERNAL.FOOD.NOV`, `ETERNAL.QC.NOV` and `ETERNAL.GOING_OUT.NOV` are `DEFINITION_PARTIAL`. The corpus defines NOV, but not how it is netted at segment level.
- `SWIGGY.QC.NOV` is `UNVERIFIED`. These are seed values; the letters publish NOV only as a percentage of GOV.
- `SWIGGY.CONSOLIDATED.ADJ_REVENUE` is `NO_OBSERVATIONS`. It is defined but was never ingested.

---

## D. Comparability rule register

File: `docs/registers/comparability_rule_register.csv` (governance rules). The analytics rules live in `backend/app/analytics/comparability_engine.py`.

**Governance rules (used by the workbench):**

| Rule | Pair | Tier → expected verdict |
|---|---|---|
| RULE-QCOMM-DARKSTORE-COUNT | Swiggy vs Blinkit period-end dark stores | DIRECT → COMPARABLE |
| RULE-QCOMM-NOV | QC NOV | ADJUSTED → COMPARABLE_AFTER_ADJUSTMENT (Swiggy side currently unverified, so data availability blocks it) |
| RULE-FOOD-ADJ-REV | Food adjusted revenue | DIRECTIONAL → DIRECTIONAL_ONLY |
| RULE-FOOD-GOV-NOV | Swiggy GOV vs Eternal NOV | INCOMPARABLE → BLOCKED |
| RULE-QCOMM-REVENUE-1P-BREAK | QC revenue after Q1FY26 | INCOMPARABLE → BLOCKED |
| RULE-PROFITABILITY-MARGINS | Swiggy CM % vs Eternal EBITDA | INCOMPARABLE → BLOCKED |
| RULE-DARK-STORE-PRODUCTIVITY | Orders per store-day vs store count | INCOMPARABLE → BLOCKED |

**Evidence adjustment:** Eternal food adjusted EBITDA is recomputed on GOV for Q1FY25–Q1FY26 and compared with Swiggy food adjusted EBITDA (% of GOV), giving COMPARABLE_AFTER_ADJUSTMENT. In Q1FY26 Eternal is 4.19% against Swiggy's 2.4%. Eternal's own stated 4.2% on GOV (ETERNAL-Q1FY26-P12) cross-checks the recomputation.

**Analytics registry (dashboard gaps, levels 1–4):**

- RULE-COMP-001: dark stores, L1
- RULE-COMP-002: QC NOV, L2
- RULE-COMP-003: QC revenue before Q2FY26, L3
- RULE-COMP-004: QC revenue after Q1FY26, L4
- RULE-COMP-005: food GOV, L2
- RULE-COMP-006: GOV–NOV subtraction, L4
- RULE-COMP-007: food EBITDA margin, L4
- RULE-COMP-008: MTU, L3
- RULE-COMP-009: out-of-home revenue, L3
- RULE-COMP-010: supply chain revenue, L4
- RULE-COMP-011: take rate, L4
- RULE-COMP-012: adjusted EBITDA ₹, L3
- RULE-COMP-013: food adjusted revenue, L3
- Anything unassessed defaults to L4.

**Verified demonstrations (browser and tests):**

- Dark stores in Q2FY27 come out COMPARABLE.
- Q1FY26 food margins come out COMPARABLE_AFTER_ADJUSTMENT.
- Food adjusted revenue comes out DIRECTIONAL_ONLY.
- Swiggy CM % vs Eternal EBITDA ₹ comes out BLOCKED.
- The same metric across the Blinkit 1P break comes out BLOCKED.

---

## E. Structural break register

File: `docs/registers/structural_break_register.csv` (29 rows).

**Source-verified (7):**

| Break | Effective | Materiality | Change |
|---|---|---|---|
| SB-ETERNAL-BLINKIT-1P | Q2FY26 | HIGH | Blinkit moved to owning inventory; QC revenue includes full value of goods sold |
| SB-ETERNAL-HYPERPURE-SCOPE | Q2FY26 | HIGH | Hyperpure non-restaurant business scaled down |
| SB-ETERNAL-TICKETING | Q2FY25 | HIGH | Going-out includes acquired ticketing business from 27-Aug-2024 |
| SB-ETERNAL-GOV-DISCONTINUED | Q2FY26 | MEDIUM | Segment GOV no longer published; NOV only |
| SB-ETERNAL-MARGIN-BASIS | Q1FY26 | MEDIUM | Stated margin basis moved from % of GOV to % of NOV |
| SB-SWIGGY-LYNKS | Q2FY27 | MEDIUM | B2B distribution transferred to and sold with Lynks |
| SB-ETERNAL-BISTRO-OTHERS | Q3FY25 | LOW | Bistro in "Others"; B2C NOV excludes Bistro |

None of these were restated by the company. Variance across a HIGH break is blocked. MEDIUM and LOW breaks are disclosed as caveats.

**Candidates (22):** these are automated detections with materiality `UNKNOWN`. They are shown separately in the Drift workspace and are never used to block or adjust anything.

---

## F. Evidence quality report

File: `docs/registers/evidence_quality.json`.

| Measure | Value |
|---|---|
| Source documents | 14 (all 14 PDFs resolved by checksum) |
| Physical pages / indexed pages | 513 / 509 |
| Observations | 570 |
| Verified / unverified | 560 / 10 |
| Corrected (Phase 11) | 27 |
| Derived observations | 3 |
| Observations missing a source page | 0 |
| Observations without a contract | 0 |
| Derived contracts missing a formula | 0 |
| Open source conflicts | 9 |

The 10 unverified observations are the Swiggy QC NOV seeds, which are excluded from analytics. The 9 source conflicts are recorded in `source_conflicts` and shown in the Data Status panel.

---

## G. Test report

**Automated suite:** 246 passed, 0 failed. It was run on a disposable copy of the repository and database, because tests write to the database.

- `backend/tests/test_phase12_17_research.py` has 34 test functions (48 cases with parametrisation). They cover:
  - Unit: contract validation, all four verdicts, break blocking, bps variance, exact decomposition, commitment status rules, the evaluable denominator, and rejection of cross-company derived inputs.
  - Integration: workflows A–F through the API.
  - DB integrity: every observation has a page and a contract; every derived contract has a formula; every commitment excerpt exists on its cited page.
- Regression (existing suites, all passing):
  - Retired forecasting endpoints still return 410.
  - No forecasting UI has returned.
  - Missing values stay missing and zeros stay valid.
  - The Phase 11 integrity tests pass.
  - Reports still generate with exact citations.
- API: every research endpoint has a test; the 16 called by the UI returned 200 in the browser run (no failed requests). The PDF endpoint returned `application/pdf` (4.6 MB) for `ETERNAL-Q1FY26`, linked at `#page=12`.

**End-to-end browser run** (built-in browser, `http://127.0.0.1:8000`). Each workflow was executed and its result checked, not just loaded.

| Workflow | Executed | Verified result |
|---|---|---|
| A. Metric definition | Registry: searched "blinkit adjusted revenue", opened `ETERNAL.QC.ADJ_REVENUE` | 66 contracts, 0 errors; detail shows unit, numerator by version, formula and versions |
| B. Comparability | Workbench examples 2 and 4 | COMPARABLE_AFTER_ADJUSTMENT (4.19% vs 2.4%, adjustment and inputs shown); BLOCKED for CM % vs EBITDA; both appear in history with rule-set version |
| C. Structural break | Drift workspace | Verified breaks listed with affected periods, restated flag and restrictions; candidates separated |
| D. Evidence lineage | Evidence Explorer: opened an Eternal B2C GOV observation | Complete chain shown with physical page 12; PDF link opens the served PDF |
| E. Historical analysis | Variance `ETERNAL.QC.ADJ_REVENUE` Q1FY26→Q2FY26; Instamart decomposition | `BLOCKED_BY_STRUCTURAL_BREAK` citing SB-ETERNAL-BLINKIT-1P; decomposition 1,091.1 + 203.78 + 28.12 = 1,323 exactly |
| F. Management commitment | Commitments workspace | 18 commitments with statement, target, deadline, actual and both page references; summary "Eternal 1 of 2 evaluable delivered" and "Swiggy 0 of 1" |

- **Regression in the browser:** all 15 workspaces were switched through with no JavaScript errors and no failed requests. The overview commitments widget reads from the register.
- **Mobile check:** at 375 px the page shows no horizontal overflow on any new workspace.

---

## H. Known limitations

- **Missing disclosures**
  - Blinkit order counts are not disclosed, so Blinkit productivity cannot be computed.
  - Eternal segment GOV is not published after Q1FY26, so the GOV-basis margin adjustment stops at Q1FY26.
  - Going-out-only like-for-like growth is not disclosed.
  - Swiggy consolidated adjusted revenue was not ingested.
- **Unverified values**
  - 88 Swiggy values were not individually re-checked against the PDFs (carried from Phase 11).
  - The Swiggy QC NOV seeds are unverified and excluded.
  - Eternal printed page numbers were estimated at ingestion, so lineage cites the physical page instead.
- **Incomplete metric definitions:** three Eternal segment NOV contracts are `DEFINITION_PARTIAL`.
- **Incompatible comparisons:** all comparisons marked BLOCKED in section D. Cross-company QC revenue after Q1FY26 cannot be compared on reported figures.
- **Unresolved structural breaks:** 22 automated candidates await analyst review.
- **Approximations:** none in variance or decomposition, which are exact. The statistical workbench uses at most 8 quarters, and its confidence labels say so.
- **Commitments not yet evaluable**
  - Eternal: 3 in progress, 1 pending and 2 not measurable.
  - Swiggy: 2 in progress, 4 pending and 2 not measurable.
  - CMT-SW-003 is `INSUFFICIENT_EVIDENCE` because the letter does not say whether ~75 stores means gross or net additions; net additions were +69.
  - 26 legacy commitments from the old tracker could not be located in the corpus. They are kept as `INSUFFICIENT_EVIDENCE` (`LEGACY_QUOTE_NOT_LOCATED`) and excluded from all rates.

**Recovery:**

- The database before Phase 12 is at `archive/phase11_pre_correction_20261201/foodiq_pre_p12a.db`.
- `alembic downgrade p11c_comparability_rules` drops the five new tables, and does not touch existing data.
