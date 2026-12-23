# Reading plan · 3.28 selective verification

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
