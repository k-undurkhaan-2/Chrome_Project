# ID1 ranking optimization protocol

The baseline is the native C++ ID1 scorer at `db9016b`, including its fixed
86-feature conditional-choice coefficients. Work is isolated on
`codex/id1-ranking-20261206`. Original captures and other worktrees are preserved.

Only operator-positive `status=labeled`, `in_initial_pool=true` captures whose
truth address is actually in `initial-pool.bin` are admitted. Unlabeled and
out-of-pool captures do not supply features, fitting statistics or accuracy
denominators. Snapshot checksums, selection order and population counts must
verify. Incomplete discovery is reported; evaluation covers the supplied pool.
Missing reads remain missing. Single-frame replay cannot simulate live retries.

The offline input reproduces ID1's default bounds, alignment, writable-region
and exact sampled-value filters. Truth lost at this stage is a failure in the
admitted denominator, not a reason to silently drop the capture. Scoring requests
contain no truth, process identity, acquisition timestamp or dataset name.

Twenty-six initially eligible captures belong to seven process-creation groups.
Use leave-one-process-group-out development evaluation, excluding every capture
of the test process from fitting. Report capture and equal-group accuracy, strict
unique Top-1, ties, lost truth and all regressions. Duplicate pools within a group
cannot increase that group's training weight. These reused, small-sample results
are development evidence, not independent validation.

First test refitting the existing linear choice model at ridge 0.1, with equal
process-group weight, retaining the feature contract and temperature. If needed,
compare stronger ridge 1 and 10 and a component-inclusive linear calibration;
any selected variant needs nested group exclusion. No address, raw-word template,
process or capture identity may become a predictive feature. Record every tested
variant. Prefer a single fixed linear score with the current inference cost.

Measure native `id1::rank` on the same candidate vectors in serial alternating
baseline/candidate runs after warm-up. Report paired distributions and per-pool
regressions, separately from snapshot IO/JSON and live scan/read latency. Retain
runtime cancellation checkpoints, full population evaluation and ambiguity
handling. Promotion requires higher held-out unique Top-1 and no measured
aggregate ranking slowdown. No live target execution, automatic merge or release
is part of this optimization.

## Second hypothesis, after the first fixed refit

The fixed ridge-0.1 geometry refit retained 14/23 eligible unique first choices,
and worsened two non-first ranks. Full-data refit was only 15/23. Preserve those
results as `group-results.json`. Three admitted captures are separate: one has
no recorded region metadata, and two have unaligned truth and are excluded by
ID1 before scoring. They remain in the 26-capture accounting.

Test weaker regularization (ridge 0.01 and 0.001) and inclusion of the already
computed baseline components, with linear and diagonal-quadratic geometry.
These hypotheses address underfitting and interactions without additional
memory reads. Use nested group exclusion to choose a configuration; fixed-grid
results alone cannot justify a selected-model accuracy claim. The frozen model
is the first tie preference, then linear geometry, linear combined components,
then quadratic geometry, each with stronger ridge first. All variants and fits
must be retained, including nonconvergence. Any quadratic model requires native
measurement before deciding it meets the speed requirement.

## Third hypothesis, after the existing-feature grid

None of the nine refits increases capture-level held-out unique Top-1 beyond
14/23. Nested selection is 13/23. Preserve `variant-results.json`; do not ship
these refits. Investigate a second stage restricted to every candidate within
2.0 of the frozen maximum (including boundary ties). Candidates outside this
fixed band retain their original ranking and cannot become first through this
stage. Report reference-band coverage before fitting.

For shortlisted candidates, use the already captured -128..+128-byte context
(four-byte words, excluding the searched word). Encode missingness, zero,
integer one, small positive uint32 (<=65535), aligned non-small uint32, finite
Float32 in (0,1], and finite Float32 magnitude in (1,10000]. No raw value or
address templates enter fitting. Fit equal-group conditional choice on the
shortlist with frozen score as the offset; compare ridge 10, 1 and 0.1 through
nested group exclusion, retaining frozen as the first tie choice. Exclude the
two unaligned truth captures and missing-region capture from fitting, retaining
their separate failure/unknown accounting. This is an exploratory development
hypothesis informed by the existing-feature failures, not an independent test.

Only a demonstrated improvement permits native implementation. Extra context
must be acquired as one contiguous read per shortlisted candidate; no scan
expansion or per-word context reads. Measure the complete ranking plus second
stage against baseline, and disclose that saved-snapshot IO does not establish
live end-to-end latency.
