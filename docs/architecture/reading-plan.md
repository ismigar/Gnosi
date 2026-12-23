# Book reading plan

Success means faithful, useful notes on unseen books without editorial help.
The 42 known readings measure regression. Their score cannot establish generalization.
This is the durable stage record for [project instructions](../../AGENTS.md).
Keep source excerpts, labels, prompts and per-book records private.

## Decision before 3.19

3.18 bis is closed as a diagnostic. The [dependency audit](reading-audit.md)
records the baseline. Keep the 35 unresolved ideas as regression evidence.
Do not optimize their count, add exceptions or build a dictionary from misses.
3.19 has not started. The next decision is whether to authorize the offline
integration work after the audit review. No new provider spend is authorized.

## Architecture and boundaries

1. The reader derives ideas and notes from the source. Keep a principle,
   reasoning and necessary example together. Separate independent ideas.
2. Deterministic checks enforce source identity, citation location, integrity,
   traceability and duplicates. Lexical disagreement calls for inspection.
3. The semantic reviewer locates evidence across the reading before deciding
   between faithful paraphrase, coverage elsewhere, material omission, optional
   detail, contradiction and insufficient evidence.
4. The editor proposes minimal changes to existing notes for substantiated
   defects. Preserve attribution, polarity, qualifications and original coverage.
5. The verifier checks the proposed edition against the original in a separate
   context without the editor's verdict or expected answers. Recheck citations,
   retained meaning and synthesis. Roll back failures, keep uncertainty visible
   and stop after two repair rounds. Record shared model dependencies. A second
   call to the same model cannot establish independent model agreement.

Keep reference answers and assessment controls in a separate evaluator. Seal
source-derived outputs before scoring. Exclude assisted inputs, curated plans,
labels, evaluation caches and prior verdicts from the autonomous path. Reject
unknown provenance. A cached provider response can support regression only
when source, prompt, code, model, configuration and inputs match. Record reuse
and distinguish offline replay from fresh inference.

## Before editing

Answer these questions briefly in the existing checkpoint. Carry the failure
mechanism, attempt count, candidate and evidence forward across sessions.

1. Which stage and exit criterion does this change serve?
2. What general failure mechanism has been observed?
3. Why should the change work on an unknown book without fixture identifiers?
4. Which independent measurement could disprove the improvement?
5. Does this change repair the architecture or adapt it to known answers?

Stop if any answer is missing or the proposal depends on the fixture.
After two corrective iterations on a mechanism, record the cause, alternatives
and a design decision before trying again. Renaming a stage does not reset
the count. Document any deviation, its cost and effect on acceptance before
proceeding. Obtain approval for changed scope or spend. Use local checks first,
one runner and aggregate reports. Inspect individual failures only to diagnose
a mechanism. Never count manual intervention as autonomous success.

## Roadmap and proposed ceilings

| Stage | Required evidence before advancing | Additional USD |
| --- | --- | ---: |
| 3.19 | One integrated source-only path with traceable inputs, rollback, abstention and leakage tests using synthetic controls | 0 |
| 3.20 | Replay all 42, separate assisted baselines, show no regressions and report unavailable autonomous paths as unverified | 0 |
| 3.21 | Four unseen books, one four-page excerpt each, at least 3/4 autonomous passes and no critical errors | 0.05 |
| 3.22 | Eight more unseen books, twelve total on the same frozen candidate, meeting the metrics below | 0.15 |
| 3.23 | Three complete chapters from held-out works, evaluate cross-section continuity and synthesis against the same metrics | 0.30 |
| 3.24 | Independent audit of generalization, cost, uncertainty and remaining failures before a phase 4 decision | 0 |

Recorded phase 3 spend at the audit was 3.94023579 USD with zero reserved.
The proposed additional ceiling is 0.50 USD, giving 4.44023579 USD cumulative.
These are planning figures. Check actual spend and reservations before any
authorized operation. Stop before a request could exceed a stage or joint cap.

Freeze code, prompts, model, scoring rubric, sampling rules, references and
input hashes before testing. Split by work, including translations and editions.
Vary authors, languages, subject and difficulty. Exclude prior development
material. Keep hidden references inaccessible to all five components. Include
negative controls and check that changing hidden labels cannot change outputs.
If the candidate changes, retire exposed examples to regression and use a
fresh holdout. Never discard failed or abstained readings from the denominator.

A pass requires autonomous completion, all integrity checks, faithful citations,
no accepted material contradiction and at least 95% of independently identified
essential ideas covered. A critical citation error or accepted material
contradiction stops the pilot. For 3.22 and 3.23 require at least 90% of all
assigned readings to pass, 100% faithful citations, zero accepted material
contradictions, at least 95% essential coverage overall and at most 5% of
independently supported claims wrongly rejected. Report counts and denominators.
Missing evidence or empty denominators are unverified. Small samples cannot
certify performance on complete books.

## Stage report

Replace the current column at each boundary. Preserve history in Git. Link
the frozen candidate, checks and independent verdict in the batch checkpoint.
The reviewer must inspect input provenance, fixture isolation, counterexamples,
stage alignment and costs. Block advancement on missing evidence or a failed gate.

| Measure | Before 3.19 |
| --- | --- |
| Plan progress | Diagnostic baseline audited, integration pending |
| General improvement demonstrated | None measured on unseen books |
| Case dependencies | Curated edits and references in historical replay |
| Actual autonomy | Unverified end to end |
| Cumulative provider cost | 3.94023579 USD, audit delta zero |
| Deviations | Assisted replay had been used as a progress signal |
| Next planned action | Establish a source-only path once authorized |
