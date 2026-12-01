# Phase 11 — Canonical data integrity and comparability audit (1 Dec 2026)

**Gate decision: CONDITIONAL PASS.** Eternal canonical data, fallbacks, comparability rules, narratives and
dashboard values are corrected and tested. Two data limitations remain (section 7); they are isolated and
documented, so dependent work (Phases 12–17) can proceed with those limitations carried forward.

All work was done in local commits; nothing was pushed at the time.

## 1. Canonical data correction register

Method: every one of the 170 Eternal observations was compared with the shareholder-letter source. Annexure A
tables are raster images, so each table page was rendered with PyMuPDF (110–150 dpi) and read visually; store
counts came from the letter text (and, for the image-only Q4FY26 letter, from the rendered page). The full
transcription is `data/source_evidence/eternal_source_transcription.csv` (190 values incl. "Others").
Independent check: for every quarter, food + quick commerce + going-out + Hyperpure + Others equals the reported
total for Adjusted EBITDA and Adjusted Revenue, and the three B2C segments sum to B2C NOV/GOV (all PASS, ±2 rounding).

Register: `data/source_evidence/eternal_correction_register.csv` — 57 rows: 27 value corrections, 39 lineage
corrections (cited page did not contain that table), 3 observation-type corrections (derived store counts).

| ID | Metric | Quarter | Original | Corrected | Evidence (PDF page) | Evidence type | Identity |
|---|---|---|---|---|---|---|---|
| CORR-ETERNAL-015 | going_out_adj_rev | Q1FY25 | 178 | 95 | ETERNAL-Q3FY25 p.10 | Annexure table | PASS |
| CORR-ETERNAL-017 | consolidated_adj_rev | Q1FY25 | 4594 | 4520 | ETERNAL-Q3FY25 p.10 | Annexure table | PASS |
| CORR-ETERNAL-023 | going_out_adj_rev | Q2FY27 | 290 | 304 | ETERNAL-Q2FY27 p.13 | Annexure table | PASS |
| CORR-ETERNAL-027 | hyperpure_adj_ebitda | Q1FY25 | -28 | -22 | ETERNAL-Q3FY25 p.10 | Annexure table | PASS |
| CORR-ETERNAL-028 | consolidated_adj_ebitda | Q1FY25 | 298 | 299 | ETERNAL-Q3FY25 p.10 | Annexure table | PASS |
| CORR-ETERNAL-029 | qcomm_adj_ebitda | Q2FY25 | 8 | -8 | ETERNAL-Q2FY26 p.12 | Annexure table | PASS |
| CORR-ETERNAL-030 | going_out_adj_ebitda | Q2FY25 | -7 | 16 | ETERNAL-Q2FY26 p.12 | Annexure table | PASS |
| CORR-ETERNAL-031 | hyperpure_adj_ebitda | Q2FY25 | -22 | -21 | ETERNAL-Q2FY26 p.12 | Annexure table | PASS |
| CORR-ETERNAL-032 | food_adj_ebitda | Q3FY25 | 427 | 423 | ETERNAL-Q2FY26 p.12 | Annexure table | PASS |
| CORR-ETERNAL-033 | hyperpure_adj_ebitda | Q3FY25 | -23 | -19 | ETERNAL-Q2FY26 p.12 | Annexure table | PASS |
| CORR-ETERNAL-039 | qcomm_adj_ebitda | Q3FY26 | -4 | 4 | ETERNAL-Q2FY27 p.13 | Annexure table | PASS |
| CORR-ETERNAL-040 | hyperpure_adj_ebitda | Q3FY26 | 15 | 1 | ETERNAL-Q2FY27 p.13 | Annexure table | PASS |
| CORR-ETERNAL-041 | hyperpure_adj_ebitda | Q4FY26 | 4 | 5 | ETERNAL-Q2FY27 p.13 | Annexure table | PASS |
| CORR-ETERNAL-042 | qcomm_adj_ebitda | Q1FY27 | -102 | 102 | ETERNAL-Q2FY27 p.13 | Annexure table | PASS |
| CORR-ETERNAL-043 | hyperpure_adj_ebitda | Q1FY27 | 17 | 6 | ETERNAL-Q2FY27 p.13 | Annexure table | PASS |
| CORR-ETERNAL-044 | food_adj_ebitda | Q2FY27 | 666 | 627 | ETERNAL-Q2FY27 p.13 | Annexure table | PASS |
| CORR-ETERNAL-045 | qcomm_adj_ebitda | Q2FY27 | 13 | 184 | ETERNAL-Q2FY27 p.13 | Annexure table | PASS |
| CORR-ETERNAL-046 | going_out_adj_ebitda | Q2FY27 | -36 | -64 | ETERNAL-Q2FY27 p.13 | Annexure table | PASS |
| CORR-ETERNAL-047 | hyperpure_adj_ebitda | Q2FY27 | 18 | 10 | ETERNAL-Q2FY27 p.13 | Annexure table | PASS |
| CORR-ETERNAL-050 | qcomm_darkstores | Q3FY25 | 1004 | 1007 | ETERNAL-Q3FY25 p.4 | Letter text | n/a |
| CORR-ETERNAL-051 | qcomm_darkstores | Q4FY25 | 1300 | 1301 | ETERNAL-Q1FY26 p.7 | Derived (1,544 − 243) | n/a |
| CORR-ETERNAL-052 | qcomm_darkstores | Q1FY26 | 1540 | 1544 | ETERNAL-Q1FY26 p.7 | Letter text | n/a |
| CORR-ETERNAL-053 | qcomm_darkstores | Q2FY26 | 1750 | 1816 | ETERNAL-Q2FY26 p.5 | Letter text | n/a |
| CORR-ETERNAL-054 | qcomm_darkstores | Q3FY26 | 1920 | 2027 | ETERNAL-Q3FY26 p.5 | Letter text | n/a |
| CORR-ETERNAL-055 | qcomm_darkstores | Q4FY26 | 2150 | 2243 | ETERNAL-Q4FY26 p.7 | Page image (no text layer) | n/a |
| CORR-ETERNAL-056 | qcomm_darkstores | Q1FY27 | 2410 | 2443 | ETERNAL-Q1FY27 p.4 | Letter text | n/a |
| CORR-ETERNAL-057 | qcomm_darkstores | Q2FY27 | 2700 | 2751 | ETERNAL-Q2FY27 p.7 | Letter text | n/a |

Q1FY25 and Q2FY25 store counts (639, 791) were already correct but are derived (1,007 minus reported net additions)
and are now typed `DERIVED`.

How applied: alembic `p11a_eternal_corrections` (verified backup first; refuses to run unless each row is in its
registered original state). `raw_source_value` is never changed; `analyst_notes` gets a dated note; one
`data_quality_flags` row per correction holds the full register row and the previous notes. `downgrade()` restores
the exact prior state (tested on a copy: zero row differences after up → down). Ingestion source
(`ocr_validator.COMPARATIVE_GROUND_TRUTH`, store counts) was corrected too, so a fresh build produces the same values.
`saved_scenarios` was dropped by `p11b` after its rows were written to and re-read from
`archive/retired_forecasting_20261201/data/saved_scenarios_pre_drop.json` (approved by RUT).

## 2. Metric fallback audit (`backend/app/analytics/repository.py` and callers)

| Issue | Before | After |
|---|---|---|
| `or` chains | `a or b or c` skipped a reported 0 | `_first_reported()`: 0 kept, NULL/NaN skipped; metric used is recorded (`*_source_metric`) |
| Adjusted vs reported revenue | Swiggy Supply Chain `adj_revenue_cr` = reported revenue | `adj_revenue_cr` NULL; reported revenue in `reported_revenue_cr`, labelled "(reported)" |
| GOV/NOV | Executive KPI used GOV when Eternal NOV was missing; company view picked GOV for Eternal pre-FY26 | NOV only for Eternal, GOV only for Swiggy; NULL when missing |
| Ratio denominators | Take rate / margin silently on NOV or GOV | `take_rate_basis`, `adj_ebitda_margin_basis`, `contribution_margin_basis` stored from each observation's `denominator_basis` |
| Unverified seeds | Swiggy QC NOV in INR crore (`MANAGEMENT_ESTIMATE`, conflict SC-008) used in analytics | Excluded from analytical tables (kept in `metric_observations`) |
| Defaults | Fisher-z SE 0.5 for n ≤ 3; report page default `P07` | Uninformative CI (−1, 1); page NULL when unknown |
| Hard-coded KPI | "Management delivery 80% / 83.33 / 75" | Computed from the commitment tracker |

## 3. Comparability rule audit

One decision path: `comparability_engine.classify_metric_pair()` (used by gaps, attribution, findings, reports);
`governance_service.evaluate_comparison()` for metric-id pairs. A ratio pair with different recorded denominators is
always BLOCKED; a pair with no reviewed rule is BLOCKED (previous default was "LEVEL_2 VERIFIED"). Percent units alone
never make ratios comparable.

| Rule | Before | After | Reason / evidence |
|---|---|---|---|
| RULE-PROFITABILITY-MARGINS (Swiggy CM % of GOV vs Eternal food Adj. EBITDA ₹ Cr) | ADJUSTED | **BLOCKED** | Different metric, unit and no common denominator |
| RULE-DARK-STORE-PRODUCTIVITY (orders/store/day vs store count) | ADJUSTED | **BLOCKED** | Rate vs count; Blinkit orders undisclosed |
| RULE-QCOMM-DARKSTORE-COUNT (new) | — | COMPARABLE | Both period-end store counts (SWIGGY-Q2FY27 p.7, ETERNAL-Q2FY27 p.7) |
| RULE-FOOD-ADJ-REV | DIRECT | DIRECTIONAL | Delivery-charge component scoped differently (ETERNAL-Q2FY27 p.3 vs SWIGGY-Q2FY27 p.25) |
| RULE-FOOD-GOV-NOV, RULE-QCOMM-REVENUE-1P-BREAK, RULE-QCOMM-NOV | unchanged | BLOCKED / BLOCKED / ADJUSTED | — |
| RULE-COMP-002 QC NOV | L1 | L2 | Company-defined netting |
| RULE-COMP-003 QC adj. revenue pre-1P | L2 | L3 | No disclosed bridge |
| RULE-COMP-005 Food GOV | L1 | L2 | Eternal food GOV only to Q1FY26 |
| RULE-COMP-007 Food Adj. EBITDA margin | L3 ("both on GOV") | L4 | Eternal on NOV, Swiggy on GOV — original rule text was wrong |
| RULE-COMP-008 MTU | L2 | L3, no Eternal data | Eternal MTU not in DB |
| RULE-COMP-009 Going-out adj. revenue | L2 | L3 | Acquisition not separable (ETERNAL-Q3FY25 p.10 note 1) |
| RULE-COMP-010 Supply chain revenue | L2 | L4 | Adjusted vs reported revenue; Lynks scope |
| RULE-COMP-011 Food take rate (new) | — | L4 | NOV vs GOV denominators |
| RULE-COMP-012 Adj. EBITDA ₹ (new) | — | L3 | Allocation differences |
| RULE-COMP-013 Food adj. revenue (new) | — | L3 | Matches RULE-FOOD-ADJ-REV |

DB rules updated by alembic `p11c_comparability_rules` (round-trip tested). The materialised `competitive_gaps`
table now comes from the governed engine; all 25 blocked rows have NULL gaps.

## 4. Research narrative correction register

| Location | Static claim | Finding | Now |
|---|---|---|---|
| FINDING-001 | 2,700 stores, ₹849,924/store-day, +22.0% | Stores 2,751 | Computed: ₹834,167, +19.8% |
| FINDING-002 | Swiggy 1,143 orders/store/day; Blinkit 2,700 | DB 1,192; 2,751 | Computed with pages |
| FINDING-003 | Eternal food GOV 10,769 Q2FY27; take rate 20.2% vs 24.0%; 380 bps | 10,769 is Q1FY27 NOV; no source for rates | Ratios with denominators; comparison blocked |
| FINDING-004 | Q1FY25 CM −4.5%, −₹21.92/order | DB −3.2% → −₹15.58 | Computed; detrended p from data |
| FINDING-005 | Blinkit ₹1,061→₹2,423 Cr (+128%); District 118 pts | DB ₹2,400→₹9,891 (+312%); "53%" was consolidated GOV LFL | Computed + Eternal's 44% LFL footnote |
| FINDING-006 | Spread 315→242 bps | NOV vs GOV denominators | Both series shown, spread not computed |
| FINDING-007 | "Broke even around 1,000 stores"; Swiggy 550 stores, −4.5% | Blinkit first non-negative Adj. EBITDA Q3FY26 at 2,027 | Computed |
| FINDING-008 | ₹2,423 vs ₹398; "1.7–2.0x" | DB ₹9,891 vs ₹1,038; NOV ratio needs verified Swiggy NOV | Revenue ratio blocked; NOV ratio n/a |
| Workbench RQ-001…007 | r = 0.94/0.91; ">65% of 260 bps"; "45% business mix"; "CONFIRMED" | Unsupported | Summaries and verdicts computed from studies/findings |
| Workbench RQ-008 | Sensitivity of future profitability | Forward-looking | Retired |
| Report exec summary / competitive / metadata / credibility | "242 bps", "570", "14", "16 categories" | Static | Computed from DB |
| Report citations | Auto-"resolved" for any ETERNAL/SWIGGY prefix; finding citations pointed to page "E"/"S" | Fake resolution | Exact doc + page check; 100% resolved on generated reports |

## 5. Updated automated tests

* `backend/tests/test_phase11_integrity.py` — 28 tests: corrected values (10 parametrised), all 170 Eternal values vs
  transcription, accounting identities, ingestion ground truth = transcription, audit trail, every observation cites an
  existing page, report citations resolve, zero vs NULL, no revenue/GOV-NOV substitution, CM%-vs-₹ blocked, unknown
  pairs blocked, denominator mismatch blocked, no margin spread, blocked gaps NULL, basis labels in UI, no known wrong
  figures in findings, Data Status from DB.
* 17 existing assertions updated because they encoded the wrong values (2,700 stores, 242/315 bps, −21.92, 849,924,
  8 workbench questions, L2/L3 levels). Each change is commented in the test.

## 6. Before-and-after validation

| | Before Phase 11 | After |
|---|---|---|
| pytest (on a copy; the suite writes to the DB) | 170 passed (encoding wrong values) | **198 passed, 0 failed** |
| Eternal values matching source | 143 / 170 | 170 / 170 |
| Report citation resolution (exact) | 50% when checked exactly | 100% |
| Browser: all tabs, console errors | — | 0 errors; Data Status, company view, competitive table, margin bridge, overview checked |
| `PRAGMA integrity_check` | ok | ok |

## 7. Remaining unresolved discrepancies

1. **Swiggy values not fully re-verified.** An automated check found 312 of 400 Swiggy values in the cited page text;
   the other 88 are mostly chart labels (rendered image check of SWIGGY-Q2FY27 p.7 matched). A full visual pass like
   Eternal's has not been done.
2. **Swiggy quick-commerce NOV in INR crore** is an unverified seed series (`MANAGEMENT_ESTIMATE`, SC-008). It is
   excluded from analytics, so Instamart NOV-based ratios show as unavailable. Q1FY27 (5,817) and Q2FY27 (6,594) do
   appear in letter text and could be promoted after review.
3. Swiggy consolidated Adjusted Revenue is not ingested (shown as "Not in database").
4. `structural_breaks.py` still contains a hard-coded District "118 percentage points inorganic" figure (carried to Phase 14).
5. Commitments still live in two sources (Python list vs DB) — Phase 17.
