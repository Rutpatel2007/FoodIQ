# FoodIQ User Guide

FoodIQ helps you check, compare and report on the historical disclosures of Eternal Limited (Zomato, Blinkit, District, Hyperpure) and Swiggy Limited (Food delivery, Instamart, Out-of-home). It does not forecast, and it is not investment advice.

## The main workflow: compare two companies defensibly

1. **Sign in.** Your administrator creates your account and role.
2. **Find a metric:** open *Metric Registry* and search, for example "instamart gov". Each entry is a *contract* that records:
   - the company's own definition, and the page it comes from;
   - the unit, numerator and denominator;
   - its versions;
   - its status: ACTIVE, DEFINITION_PARTIAL or DISCONTINUED.
3. **Check where a number comes from:** in *Evidence Explorer*, open an observation. The lineage shows:
   - the PDF and its physical page (the link opens the PDF at that page);
   - the raw extraction;
   - any correction, with its reason.
4. **Compare with the other company:** in *Comparability Workbench*, choose two metrics and a quarter. The engine checks 15 dimensions (definition, numerator, denominator, unit, period, structural breaks, source reliability and more) and returns one of:

   | Verdict | What you may do |
   |---|---|
   | COMPARABLE | Subtract, divide and rank the values |
   | COMPARABLE AFTER ADJUSTMENT | Compare only the adjusted values; the adjustment and its inputs are shown |
   | DIRECTIONAL ONLY | Say which is higher; no gap, ratio or ranking |
   | BLOCKED | Do not compare at all. The reasons are listed (for example GOV vs NOV, or % of GOV vs % of NOV) |

5. **Check for reporting changes:** *Definition Drift* lists source-verified structural breaks, such as Blinkit's switch to owning inventory in Q2FY26 or the ticketing acquisition in Going-out. FoodIQ refuses changes across a high-materiality break.
6. **Look at history:** *Historical Analysis* shows a metric by quarter. Its tools are:
   - each value's evidence class;
   - break markers on the chart;
   - a period change in % or bps, with its inputs;
   - an exact decomposition of GOV into volume, value-per-order and interaction effects.
7. **Generate a report:** in *Research Reports*, pick a type and its parameters. Every report:
   - labels each figure: **R** reported, **D** calculated by FoodIQ, **M** management's statement, **A** analyst interpretation, **C** comparability limitation, **–** not available;
   - cites the PDF page behind every reported figure;
   - lists every calculation with its inputs in an appendix, so you can reproduce it;
   - is validated before it can be marked VERIFIED, and is versioned;
   - is marked *source data changed* if its data is corrected afterwards.

   Export as PDF, HTML or CSV.

## Checking a published claim

In *Published Claim Audit*:

- Open a claim to see its exact wording and source, then each check:
  - the stored value with its page;
  - the recalculation, with the rounding range allowed;
  - the comparability verdict, for comparisons;
  - the management statement, for causal claims.
- The engine **proposes** a verdict: Correct, Correct with qualification, Misleading, Incorrect, Incomparable or Unsupported.
- A **reviewer** approves or overrides it with a reason. Only then is it final.
- Every action is kept in the claim's history.
- Analysts can enter new claims (exact wording, source, date) with structured checks.

## What the labels mean for missing data

| You see | Meaning |
|---|---|
| Not disclosed | The company did not publish it in the archived documents |
| Unverified (excluded) | A value exists but has not passed verification; it is never used in calculations |
| Not computable / blocked | The inputs are missing, or the rules forbid the calculation |
| 0 | A real reported zero |

FoodIQ never fills a gap with an estimate.

## Methodology in brief

- **Sources:** the 14 archived shareholder letters and investor documents (Eternal Q3FY25 to Q2FY27 plus an April 2025 presentation; Swiggy Q1FY26 to Q2FY27). Every stored value is located on its cited page.
- **Verification:** values come from text tables, a row-aware check, or chart labels read visually. 27 Eternal values and 9 Swiggy page references were corrected from the PDFs, with the originals kept.
- **Comparability:** rule set `FIQ-CMP-2026.12.01`. A pair with no reviewed rule defaults to DIRECTIONAL ONLY: similar names are not proof of equivalence.
- **Commitments:** only statements located verbatim on a page are evaluated. Only Delivered, Partially delivered and Not delivered count in the denominator.

## Known limitations

- Coverage is two companies and Q1FY25 to Q2FY27.
- Swiggy's FY25 quarters come from the FY26 letters' comparative tables.
- Eternal's printed page numbers are estimated, so FoodIQ cites physical pages.
- Some measures are not disclosed:
  - Blinkit order counts;
  - Eternal segment GOV after Q1FY26;
  - Swiggy quick-commerce NOV in rupees before Q1FY27.
- Two break candidates need letters that are not in the archive.
- The 31-claim audit sample is illustrative. Its verdicts are proposals until a reviewer signs off.
- The AI assistant is switched off.

Full details are in `docs/MILESTONE1_PRELAUNCH_AUDIT_2026-12-01.md` and the phase reports in `docs/`.
