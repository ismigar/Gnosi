# Reading dependency audit before 3.19

Scope is a static inspection of source and historical replay inputs. No new
readings, provider requests, production changes or quality claims. Follow the
[reading plan](reading-plan.md) for the next decision.

## Findings

| Boundary | Evidence | Consequence |
| --- | --- | --- |
| Assisted input, confirmed | Private 3.18 base.py loads ranked omissions and selects a corrected baseline by reading ID. plan.py groups indices and loads prepared text. 108 ideas became 94 units. | The 73 retained ideas demonstrate conditional integration. They cannot count as autonomous discovery, writing or placement from raw source. |
| Integration gap, confirmed | At 7819a8e0c, backend/services/reading_material_recovery.py consumes text, candidate positions, citations, alternatives and caller-supplied checks. A repository search for reading_material_recovery finds only a test importer. | The offline service alone does not demonstrate a connected product workflow. Require a trace from original source to final edition without a prepared answer plan. |
| Different candidates, confirmed | Frozen replay base bf3280013 plus the recovery service differs from daily base 7819a8e0c. The previous day's 5b4139fc7 includes the replay base. The current daily base lacks parallel_contrast.py and editorial_agent.py from that snapshot. | Never transfer a replay pass to the assembled application. Reconcile dependencies and freeze one candidate before measuring it. |
| Vocabulary sensitivity, risk | In bf3280013 and 5b4139fc7, parallel_contrast.py uses a trial context, fixed Spanish/Catalan groups including a proper-name pair, ordered matches and a length limit. | This is evidence of restricted lexical coverage. It does not show a book-specific approval or explain every rejection. Test unfamiliar synonyms, unrelated names, negation, reversed roles and length boundaries before relying on it. |
| Reference separation, limited evidence | At 7819a8e0c semantic_reading.py calls review_plans and check_final_notes. audit_reference_context.py binds numbered source evidence to a review occurrence. tests/manual/support_audit.py and omission_priority.py process reviewed decisions. | Source identifiers serve traceability. Keep assessment decisions outside the runtime. Static imports cannot exclude indirect prompts, cache leakage or dynamically loaded data. |

The historical 24 rejected ideas came from 18 grouped proposals. Editorial
review found 17 supported on cited pages, two requiring more context and five
requiring revision. This selected set cannot estimate a population error rate.
Keep all 35 unresolved ideas as diagnostics. No case was repaired in this audit.

## Reproduction and limits

The private evidence bundle is Fase3/Pre-3.19 (scan.py and scan.log). Run
the script from a checkout containing all three commits with the original
private 3.17-sexies and 3.18 inputs alongside that bundle. It reads Git blobs
with ls-tree and cat-file, without executing the engine. For each commit it
checks Python files under backend/domains/llm_wiki and backend/services/reading_*.

| Revision | Files | Exact eight-word matches | Selected token hits |
| --- | ---: | ---: | --- |
| 7819a8e0c | 221 | 0 | None |
| bf3280013 | 236 | 0 | One proper-name token in parallel_contrast.py |
| 5b4139fc7 | 236 | 0 | Same token |

The scan compares consecutive Unicode word tokens after NFC normalization
and case folding against 108 reference descriptions and 151 nonempty lines
from four formulation files. It also checks selected names, reading IDs,
fixture paths and manual evaluator names. Inspect imports with
`git grep -n reading_material_recovery 7819a8e0c -- '*.py'` and compare
`git diff 7819a8e0c bf3280013 -- backend/domains/llm_wiki`.
Absence of literal matches cannot rule out shorter rules, paraphrases,
configuration, data outside these paths or training contamination. Blind
evaluation remains necessary.
