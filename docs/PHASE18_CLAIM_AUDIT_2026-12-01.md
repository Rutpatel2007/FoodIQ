# Phase 18: Published Claim Audit

Date: 2026-12-01 · Schema `p18c_claim_audit` · Engine `FIQ-CLAIM-2026.12.01`

**Gate: CONDITIONAL PASS.**

Real claims can be audited end to end, and all the following are tested:

- Original wording is preserved and located in its source.
- Numbers are recalculated in the backend, with rounding bands.
- Comparisons run through the comparability engine.
- Causal claims are handled separately from numerical ones.
- Human review works, and its history is kept.

The condition is that no sample verdict has been finalised by a human reviewer yet. All 31 sample claims are *awaiting review* by design, because neither the system nor an AI may finalise a verdict. A named analyst has to review them in the workspace before any verdict counts as published.

## What a researcher can do

The **Published Claim Audit** workspace is in the sidebar under the research tools.

**Find claims.** Search by text, source or metric. Filter by company, claim type, verdict, review status and publication date range.

**Open a claim** to see:

- The exact original wording and the source publication, with a link to the cited PDF page.
- The engine's proposed verdict and its rationale.
- The metric contracts, the expected definition and the method.
- Every check, each with:
  - its outcome;
  - the input values and the page each one came from;
  - the recomputed figure and the rounding range;
  - any structural breaks crossed;
  - for comparisons, the comparability verdict with the allowed and prohibited interpretation and any adjustment.

**Review a claim.** A named reviewer can:

- approve the proposal;
- override it to another verdict, which requires a written reason;
- return it for evidence, which also requires a reason;
- reopen it.

Each review can carry a correction or qualification. Every action is appended to the claim's history with:

- actor and actor type (human or system)
- timestamp
- status change
- proposed and final verdict
- the change made
- the reason
- evidence page references

**Enter a new claim.** Paste the exact wording, the source, author and date, and optionally structured checks. The engine evaluates it straight away and the claim waits for review.

**Read the summary.** It is computed from the database, and every count shows its denominator (for example, "Final verdicts (of 2 reviewed)" and "Proposed by the engine (of 31)"). It also states that the sample is not representative.

## How a verdict is produced

1. Analysts break a claim into structured checks. Nine check types exist:
   - `source_text`
   - `value`
   - `change`
   - `expression`
   - `direction`
   - `comparison`
   - `causal`
   - `not_verifiable`
   - `assessment`
2. The engine (`backend/app/claims/engine.py`) runs each check against the database through the existing registry services. Nothing is computed in the browser.
   - **Values and changes** are read through the metric contracts. A claimed figure passes when it matches exactly at the precision it was written in, or when it falls inside the range created by rounding the inputs. For example, Swiggy's "improved by 99bps" is checked against margins published to one decimal, so the range is 90 to 110 bps.
   - **Changes across a HIGH-materiality structural break** are MISLEADING, unless the claim itself discloses the break, in which case they are a qualification.
   - **Comparisons** call the comparability engine and respect its verdict:
     - BLOCKED → INCOMPARABLE.
     - DIRECTIONAL_ONLY with a precise gap → MISLEADING.
     - COMPARABLE_AFTER_ADJUSTMENT → the gap is recomputed on the adjusted basis.
     - Every comparison is logged in `comparability_evaluations`.
   - **Causal checks** separate three situations:
     - management stated the cause, with the excerpt located on its page;
     - the driver data are disclosed and move consistently, which shows association only;
     - no source states the cause.
     - A causal claim is never plain CORRECT.
   - **Missing or unverified inputs** give UNSUPPORTED. Missing values are never treated as zero.
3. The verdict follows the most serious check outcome, in this order:

   INCORRECT > INCOMPARABLE > MISLEADING > UNSUPPORTED > CORRECT WITH QUALIFICATION > CORRECT

4. A check that fails to run becomes UNSUPPORTED with the error shown. It never produces a silent verdict.
5. The proposal stays a proposal. Only a named human reviewer sets `final_verdict`; reviewer names that look like system or AI actors are refused. If a later re-evaluation changes the proposal for a reviewed claim, the claim returns to *awaiting review*.

## The sample (31 claims)

The sample was selected by hand, and every claim's wording is located in its cited source.

**Sources:**

- 20 claims from the companies' own letters (highlights and CFO answers, Q3FY25 to Q2FY27).
- 11 claims from FoodIQ's own report REP-20261108074400-4282ad, published on 8 Nov 2026 before the Phase 11 audit. That report is kept as the claim source at `data/claims/source_reports/`.
- No third-party articles were copied into the register. Analysts can enter them through the workspace.

**Proposed verdicts:**

| Proposed verdict | Count | Examples |
|---|---|---|
| CORRECT | 16 | Swiggy consolidated adjusted revenue +33.8% YoY; Blinkit NOV +79.3% YoY and 308 net new stores; Eternal consolidated adjusted EBITDA +197% YoY |
| CORRECT WITH QUALIFICATION | 2 | Eternal Q3FY25 "losses increased… largely due to accelerated investments in… store network" (figures verified, cause is management's, stores did rise); Going-out loss "driven by… category creation" (spend not disclosed) |
| MISLEADING | 2 | "~118 percentage points" of District growth (consolidated like-for-like subtracted from segment growth); ESOP contrast between the companies (both exclude share-based payments) |
| INCORRECT | 6 | Food margin "spread 315 bps" (permitted basis gives 258 bps); Blinkit revenue "₹1,061 Cr to ₹2,423 Cr" (sources: 2,400 and 9,891); Instamart CM "-4.5%" in Q1FY25 (source: -3.2%); "1,143 orders/store/day" (source: 1,192); "₹849,924 / store-day… 2,700 stores" (2,751 stores give ₹834,167) |
| INCOMPARABLE | 1 | Swiggy take rate "~380 bps higher" than Eternal's (GOV vs NOV denominators; blocked) |
| UNSUPPORTED | 4 | Swiggy quick-commerce NOV +34.8% YoY (Q2FY26 base not published in INR); nAOV "from INR 485"; Eternal like-for-like revenue growth 58%; Hyperpure like-for-like growth 22.7% |

Seven of the 16 CORRECT proposals depend on the rounding range rather than an exact match, and their detail says so. They are mostly bps changes computed from margins published to one decimal. The comparability statement CLM-FQ-010 ("direct revenue comparison is BLOCKED") is CORRECT because the engine confirms the block.

**Pattern in the results:** the company claims hold up; FoodIQ's own pre-audit claims do not. Of the 11 claims from FoodIQ's own pre-audit report:

- 6 are incorrect;
- 2 are misleading;
- 1 is incomparable;
- 2 are correct.

## Verification

- **Tests:** `backend/tests/test_phase18_claim_audit.py`, 20 tests. Full suite: 278 passed. They cover:
  - wording preserved byte for byte and located in its source;
  - no failed checks;
  - the expected verdict for 8 reference claims;
  - the rounding range being reported;
  - comparisons always logged by the comparability engine;
  - a blocked comparison cannot pass even when the number matches;
  - causal claims are never plain CORRECT;
  - growth across a break is MISLEADING unless disclosed;
  - a missing value gives UNSUPPORTED, not zero;
  - the summary denominators;
  - the review rules (named human, a reason for overrides, AI names refused);
  - history kept after a re-evaluation;
  - API claim entry.
- **Browser** (built-in, against a test copy of the database so the live register stays unreviewed):
  - Loaded the summary and list (31 claims).
  - Filters: INCORRECT → 6, cross-company → 4; search for "spread".
  - Opened CLM-FQ-001 with both comparability evaluations.
  - Approve with no name was refused. Approve with a name worked.
  - Override with no reason was refused. Override with a reason worked.
  - The summary updated to "2 of 31 reviewed".
  - Entered a new claim and saw it evaluated as CORRECT.
  - Opened its PDF evidence link (200, application/pdf).
  - The only console errors were the two deliberate 422 rejections.
- **Migration:** p18c creates two new tables and downgrades by dropping them. Backup: `archive/phase11_pre_correction_20261201/foodiq_pre_p18c.db`.

## Limitations

- No human reviewer has finalised any sample verdict yet, so every count of *final* verdicts is zero until an analyst reviews the claims.
- Claims are broken into checks by an analyst. Without checks, a new claim is recorded as UNSUPPORTED. Nothing extracts checks automatically; Phase 20's optional AI may propose checks, but only for human confirmation.
- The sample is illustrative, not representative. It contains no third-party claims.
- Causal claims are graded only as far as the disclosures allow. FoodIQ does not test causation.
- Reviewer identity is a typed name until authentication is added (Milestone 6).
- On a phone-width screen the main content area of the whole application is too narrow. This predates Phase 18 and is scheduled for Milestone 6.
