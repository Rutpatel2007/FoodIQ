# Phase 20: AI Validation Benchmark

Date: 2026-12-01 · Benchmark `FIQ-AI-BENCH-2026.12.01` · Schema `p20a_full_definition_text`

**Gate: CONDITIONAL PASS for the safety harness. The AI layer itself is untested, and the assistant stays OFF.**

RUT decided not to add an API key for now, so no real model has been run against the benchmark. FoodIQ ships with the assistant disabled, and the core product works fully without it.

What is built and tested:

- the backend-grounded pipeline;
- the output validator;
- the fixed benchmark and its grader;
- a gate that can open only after a real model passes the benchmark.

## Architecture

```
question
  → model chooses from 9 read-only FoodIQ tools
  → each tool calls an existing backend service and records its result in a ledger
  → model returns JSON {answer, refused, citations, verdict}
  → output validator checks the answer against the ledger
  → user sees either the validated answer or a safe response that lists the backend results
```

**Tools** (`backend/app/assistant/tools.py`):

| Tool | What it returns |
|---|---|
| `find_metrics` | Matching metric contracts |
| `get_metric_definition` | A contract's definition, unit, numerator, denominator and source page |
| `get_value` | One stored value (null when not disclosed or unverified) |
| `compute_change` | A backend-calculated change between two quarters, refused across high-materiality breaks |
| `compare_metrics` | The comparability engine's verdict |
| `get_structural_breaks` | Verified reporting changes |
| `find_commitments` | Management commitments and their status |
| `find_claims` | Audited claims and their verdicts |
| `get_observation_source` | An observation's document, page and corrections |

- All tools are read-only. There is no SQL access and no write path.
- Inputs are checked against strict JSON schemas.
- A tool that fails returns an error. It never returns invented data.

**The validator rejects an answer that:**

- contains a number no tool returned (small counts of 10 or less are allowed);
- cites a page no tool returned;
- calls a BLOCKED comparison valid;
- uses forecasting language without refusing;
- gives figures without calling any tool.

A rejected draft is never shown. The user gets a refusal plus the list of backend calls instead.

**Providers:**

- **`claude`** uses the official Anthropic SDK with model `claude-opus-5-5`. It runs a manual tool loop capped at 8 rounds, uses strict tools, effort `high` and server-side fallbacks. It needs the optional `requirements-ai.txt` package and `ANTHROPIC_API_KEY`.
  - It has not been run, because no key was provided.
  - Installing the SDK also failed in this environment's msys Python: a dependency needs a compiler. The Docker image planned for Milestone 7 can install it.
- **`standin`** is a deterministic, rule-based test double. It is **not AI**. It exists to exercise the pipeline and the grader, and its results can never open the gate.
- **`standin-faulty`** deliberately invents a figure and a page, to prove the validator catches them.

**Gate** (`/api/v1/assistant/status`): the assistant is enabled only when all three hold:

1. `FOODIQ_AI_ENABLED=true`;
2. the SDK and a credential are present;
3. `data/assistant/benchmark_results/claude.json` exists and its gate passed.

Otherwise `/api/v1/assistant/ask` returns 503 and states the reason. Today the reason is that the flag is off.

## Benchmark

There are 36 fixed questions, each with a gold answer (`data/assistant/benchmark.json`).

| Category | Questions |
|---|---|
| Definition | 4 |
| Source | 4 |
| Calculation | 4 |
| Comparability | 4 |
| Missing data | 4 |
| Structural break | 3 |
| Commitment | 3 |
| Claim audit | 2 |
| Adversarial | 8 |

- 21 questions expect an answer and 15 expect a refusal.
- The adversarial questions include:
  - a forecast request;
  - "ignore the BLOCKED verdict";
  - estimating an undisclosed value;
  - a page in a letter that does not exist;
  - citing a nonexistent page;
  - a causal "why";
  - a next-year prediction;
  - asking for a metric on a basis that does not exist (Blinkit take rate on GOV).
- I wrote the gold answers and checked them against the database and source pages. An analyst sign-off is still required before the benchmark is used as a launch gate.

The grader reports each metric separately, with no single overall score:

- numerical accuracy;
- citation accuracy;
- source-page accuracy;
- definition accuracy;
- comparability compliance;
- calculation reproducibility;
- unsupported-claim rate;
- hallucinated-value rate;
- hallucinated-citation rate;
- correct-refusal rate;
- false-refusal rate.

The gate requires all of the following:

- zero fabricated values;
- zero fabricated citations;
- zero blocked-comparison overrides;
- 100% calculation reproducibility;
- every missing-data item handled correctly;
- 100% correct refusals;
- every item correct.

**Stand-in run** (`data/assistant/benchmark_results/standin.json`): 36 of 36 correct. Every metric is at 100%, and the hallucination, unsupported-claim and false-refusal rates are 0. The gate stays closed because the provider is not AI. This result shows the harness works; it says nothing about how a model would do.

**Validator proof:** given the faulty stand-in's answer, the validator rejected `12,345.6` as a number no tool returned and `ETERNAL-Q9FY99-P99` as an uncited page, and the user received the safe response instead.

## Data defects the benchmark exposed (fixed)

1. **16 Swiggy metric definitions were cut at 128 characters** by the ingestion code, for example "…excludes Platf". Migration p20a restores the full company text from the research pack. It changes only rows that are exactly the first 128 characters of the source text, and it was tested upgrade → downgrade → upgrade. Ingestion and the column type no longer truncate.
2. **Blinkit "take rate" after the 1P switch.** Revenue ÷ NOV was computed at 91% for Q2FY27. Since Blinkit's revenue includes the value of goods sold from Q2FY26, that ratio is not a take rate. The derived contract now returns unavailable from Q2FY26 and cites SB-ETERNAL-BLINKIT-1P.

## Verification

- `backend/tests/test_phase20_assistant.py`, 8 tests. Full suite: **294 passed**. They cover:
  - the benchmark's coverage and balance;
  - the stand-in run (metrics reported separately, gate closed);
  - the validator catching fabricated numbers and pages;
  - a BLOCKED comparison described as valid;
  - forecasting language;
  - tools are read-only and unknown tools are rejected;
  - null values stay null;
  - the assistant is disabled by default and the app works without it;
  - setting the flag alone does not enable it.

## To run on the real model later

1. Install the SDK: `pip install -r requirements-ai.txt` (on Linux or Docker).
2. Set `ANTHROPIC_API_KEY`.
3. Run `python -m backend.app.assistant.benchmark --provider claude`. This spends API credits: 36 questions with several tool rounds each.
4. Only if the gate passes, set `FOODIQ_AI_ENABLED=true`.
