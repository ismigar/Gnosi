# Reading plan · 3.28 selective verification

## Version 7 live pilot decision

Stop after the first panel. The reviewer returned 19 checks for eight
targets in 3,370 output tokens. All targets received direct verdicts and
the response passed structural validation. Nine checks used joint evidence.
Five joint judgments across three fields triggered local conflict vetoes.
These are pending discrepancies, not five confirmed errors in the draft.

One of two cross-note links matched direct evidence. The other linked
both sentences of a footnote. The archived direct judgment confirmed
only the second sentence. A joint direct endorsement was unavailable.
This comparison uses an older contract for the covering field. It cannot
establish how a fresh version 7 reviewer would judge that field.

No second panel, extension or retry ran. The single call cost 0.0500565 USD
of the remaining 0.646929 USD. All three attempts together used 0.1531275 USD
of the original 0.75 USD. The unused 0.5968725 USD remains unspent.

The four-window replay used 450 historical judgments plus the 19 new ones.
The newest panel replaced the prior pilot panel. Structural reconstruction
remained at 22/28. All four readings abstained. No notes or gates changed.

## Joint evidence contract

Version 7 accepts a single literal source ID or an explicit mapping of ordered
claim parts to cited source IDs. Parts must reproduce the whole supported field,
including qualifications. An inseparable part can require multiple spans.
The reviewer judges the parts and their combination. Local checks reconstruct
each literal, verify unique occurrence on the cited page, and veto detected
conflicts. The checks cannot establish meaning without a reviewer judgment.

A cross-note link requires the same covering field and direct joint mapping
in that pass. Source order within a part is immaterial. Subsets, adjacency,
and multiple separate endorsements cannot create a joint endorsement.
The independent pass does not receive the first mapping.

Offline replay of 482 mixed judgments reproduced the same 22/28 reconstructible
panels and four abstentions. There were no explicit joint votes in those
archives. In a separate assisted probe, two identical mappings for the disputed
footnote matched structurally. The existing condition guard still vetoed the
claim because one fragment qualified its scope. The probe did not change the
archived judgments. Semantic validity on new books and the cost of the new
response format remain unmeasured.

## Offline audit of exact evidence matching

The gate compares a supplementary cross-note link with direct support for
the covering field in the same pass. It checks field, page and literal text.
It does not require the two independent passes to select identical spans.

Among 482 mixed judgments, three links had both field identifiers. Two
matched exactly. The unmatched link and the direct citation were adjacent
sentences in one footnote. One restricts the scope of the argument, the
other gives examples beyond that scope. Together they support the idea.
The first alone is insufficient to confirm the full claim. This is a
possible missed contextual link, with no established false rejection of
a standalone span. Five legacy links lacked sufficient identifiers.

Of 65 fields with direct cited support in both passes, ten had disjoint
span selections. These differences did not trigger the cross-note gate.
The sample is too small to estimate a semantic false-rejection rate.

A field-only or adjacency rule would accept all three links. Both also
accepted a synthetic substitution where the adjacent citation lacked the
examples the field asserted. An isolated field-only replay left all four
outcomes unchanged. Other vetoes still applied, including missing legacy
identifiers before the exact-match test.

Keep the exact check. Evaluate explicitly linked multi-span evidence
offline, with clause-level coverage and negative controls, before any
change to acceptance. No provider calls, engine changes or releases.

## Resized pilot decision

Stop after the first resized panel at revision `6957abf5a`. The reviewer
returned 32 judgments for eight targets, using 3,087 of 4,096 output tokens.
All targets received direct verdicts and the response passed structural
validation. One uncited proposal remained pending. Only two of three
cross-note links had direct support for the same field and exact span in
the archived review. The third pointed to a different cited span from
the one directly confirmed in both archived passes. This leaves an
unconfirmed link, not proof of a semantic error. Neither the second pilot
panel nor the extension ran.

A single call cost 0.046459 USD. Across both attempts, 0.103071 USD was
spent from the 0.75 USD allocation. The unused 0.646929 USD is not a
release to continue. No reservation remains.

Offline revalidation replaced 35 historical judgments with 32 new ones.
Of 28 panels, 22 could be structurally reconstructed. All four windows
abstained. The first window also retains incomplete legacy identifiers
outside the pilot and a missing direct verdict. No automatic edits or
gate changes were applied. A full reference audit is still required even
when a single panel fits.

## Original decision

Stop the paid pilot. The first request covered 11 fields under the version 6
evidence contract at revision `ef9642e0a`. The response exhausted the 4,096
output tokens and failed the completeness check. No partial verdict was used.
The second pilot request and the extension were withheld. This measures a
delivery failure. Semantic accuracy under the new contract remains unknown.

The two planned panels exercised cross-note references and missing direct
verdicts with uncited evidence. Both required complete, valid responses,
direct judgments for every target, independently supported cross-note links,
explicit proposals for uncited evidence and no unsupported approvals.
A failure on either panel stopped further spending.

## Original tracking

| Measure | 3.28 result |
| --- | --- |
| Plan progress | Pilot stopped on the first of two panels. Extension blocked |
| General improvement demonstrated | None. The output cap was reached before the contract could be assessed |
| Case dependencies | Four retired windows. Panel selection by failure mechanism. No expected judgments in prompts |
| Actual autonomy | No new complete verdict. Offline replay of 485 historical checks reconstructed 18/24 panels. All four windows abstained |
| Cumulative provider cost | Estimated 5.45689086 USD overall. One reviewer call cost 0.056612 USD of the additional 0.75 USD. No outstanding reservations |
| Deviations | No new reader calls, no retry and no substitution of partial output for an archived result |
| Next planned action | Assess output sizing offline before any separately authorized pilot. Preserve the semantic gates |

Replays before and after the pilot were identical. Three panels lack precise
cross-note identifiers and three others lack mandatory direct verdicts.
Fifteen proposed evidence links and three explicit uncertainties remain
unresolved. Reconstruction is a compatibility check only. No engine behavior
or acceptance threshold changed in this stage.
