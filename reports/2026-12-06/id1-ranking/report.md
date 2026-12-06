# Native ID1 ranking optimization

The native C++ candidate adds typed-context refinement to the frozen ID1 ranker.
Nested process-group exclusion improves unique Top-1 from **14/23 (60.87%) to
22/23 (95.65%)** on the captures whose truth survives the reproducible ID1
input filter. Equal-process-group accuracy increases from 65% to 95%.
The final ridge-1 model gives 23/23 in both fixed-specification group exclusion
and native full-data replay. Those 23/23 figures are model-selection diagnostics
and resubstitution, respectively; they are not independent validation.

The branch is `codex/id1-ranking-20261206`, based on native ID1 release source
`db9016bfd0c9c23769242a1306f51ddb87fa1a66`. The original worktrees, frozen model,
CT implementation and captured inputs are preserved. No merge or release is
part of this change.

## Admitted data and denominators

`inventory.json` records every admitted capture, exclusion, source hash and mtime.
Only operator-positive `status=labeled`, `in_initial_pool=true` captures with
actual truth membership in the binary initial pool enter this study. Four
unlabeled captures and one capture with no annotation are excluded before any
feature extraction. No unlabeled capture supplies training statistics.

The 26 admitted captures contain 352,777 supplied candidate occurrences and
seven distinct process-creation identities. The same process can produce several
correlated captures; it is never split between training and its held-out test.

| Accounting | Captures | Treatment |
| --- | ---: | --- |
| Truth survives reproducible ID1 input filtering | 23 | Five process groups; full ranking and group-excluded evaluation |
| Truth in supplied pool, but not four-byte aligned | 2 | P04/P05, one shared group; retained as ID1 prefilter failures |
| Region observations absent | 1 | P01; eligibility cannot be reconstructed, so computation is unknown |
| Total admitted | 26 | No silent removal of failures or unknown computation |

Twenty-five input-filter evaluations score 252,418 candidate occurrences. The
23 truth-retaining evaluations account for 252,410 of those occurrences. ID1's
existing bounds, four-byte alignment, writable/readable regions and exact sampled
Float32 bits are preserved. Changed values stay changed; discovery bytes are
never substituted for sampled bytes. Missing neighboring words remain missing.
P01 is explicitly uncomputable, not an empty successful population.

Across all 25 computable captures, including the two alignment failures,
baseline versus nested candidate success is **14/25 (56%) versus 22/25 (88%)**.
Across all 26 admitted captures, demonstrated successes are 14 versus 22,
with P01 still unknown. The final model's full-data replay demonstrates 23
successes, two prefilter failures and one unknown across that same planned set.

Several quick captures have incomplete discovery or partial observations. The
results describe the supplied frozen pools, not a complete live-process census.
All fitted band contexts are fully readable in the saved snapshots. A single
frame cannot reproduce ID1's live immediate retry, delayed recheck or subsequent
value changes. Other pool members have no independently verified negative labels;
this report makes no specificity, AUROC or probability-calibration claim.

## Selection and implemented behavior

The first refit retained the existing geometry and ridge 0.1. It did not improve
held-out Top-1. The following nine configurations varied regularization,
component inclusion and diagonal quadratic terms; none exceeded 14/23 fixed
capture-level Top-1, and nested selection achieved 13/23. Their complete results
remain in `group-results.json` and `variant-results.json`.

The context hypothesis was recorded in `protocol.md` before its evaluation.
It uses every candidate within 2.0 frozen-score points of the leader, including
boundary ties. All 23 eligible truths lie within that band. A sole band member
requires no additional observation. Otherwise each member receives one
contiguous 260-byte read covering -128..+128-byte word offsets. The searched
word is excluded from the model and checked for consistency before refinement.

The 448 defined features are seven typed indicators at each of 64 neighboring
word offsets: missing, zero, integer one, small positive uint32, aligned non-small
uint32, bounded positive unit Float32 and bounded moderate-magnitude Float32.
The frozen model has 117 nonzero coefficients over 33 offsets. No absolute
candidate address, process identity, capture identity or raw truth template is
an input to prediction. Labels are joined only for admission, fitting and metrics.

Three ridge values (10, 1, 0.1) and the unchanged frozen model enter nested
group exclusion. Inner selection gives each process group equal weight and
prefers the unchanged model, then stronger regularization on ties. Every outer
group is absent from all of its inner fits and selection labels. P07 is the
one nested failure: its fold selects ridge 10 and leaves truth second. Final
selection on all development groups chooses ridge 1; its full-data fit is frozen
in `context-model.json` and `src/id1/context_model.hpp`.

Only the band is reordered; all other candidates retain their first-stage order.
The original 1e-10 ambiguity rule still determines all tied leaders. Context
failure, a changed searched value, stop or deadline failure aborts selection;
there is no successful partial refinement. Full population scoring, original
hard filtering, baseline recommendation and write/readback checks remain active.

The performance changes preserve first-stage results: baseline ranking sorts
indices instead of moving every large score record twice; six-field counters
use fixed storage instead of heap-backed trees; repeated zero-distance pairs
avoid evaluating `log2(1)`. Lua/C++ parity tests cover the original scores,
features, family sizes, baseline ordering, recommendations and frozen leaders.

## Native performance

Each of the 23 truth-retaining populations was measured in seven serial baseline/candidate pairs. Each process discarded one warm-up; pair order alternated. The same harness and compiler flags timed `id1::rank` plus candidate context refinement, with vectors and contexts already loaded. JSON, process startup, disk reads, CER calls and target scanning are outside the timed boundary. CPU frequency, affinity and unrelated host load were not controlled.

The sum of per-capture medians decreased from **954.5689 ms to 843.5207 ms (11.63% lower)**. All 23 per-capture medians improved; the seven aggregate paired ratios were below one. Raw repetitions, binary hashes and all outcomes are in `performance.json`.

| Capture | Candidates | Baseline median ms | Candidate median ms | Time reduction | Context reads |
| --- | ---: | ---: | ---: | ---: | ---: |
| P02 | 22538 | 83.450 | 77.256 | 7.42% | 0 |
| P03 | 10534 | 41.905 | 32.725 | 21.91% | 0 |
| P06 | 10635 | 41.693 | 40.164 | 3.67% | 3 |
| P07 | 7818 | 29.535 | 24.348 | 17.56% | 3 |
| P08 | 8575 | 34.978 | 30.772 | 12.03% | 0 |
| P09 | 7661 | 28.795 | 24.083 | 16.37% | 4 |
| P10 | 12211 | 45.533 | 38.301 | 15.88% | 2 |
| P11 | 12829 | 45.563 | 42.242 | 7.29% | 3 |
| P12 | 13567 | 51.304 | 41.824 | 18.48% | 3 |
| P13 | 13058 | 51.051 | 45.402 | 11.07% | 3 |
| P14 | 6913 | 27.800 | 22.953 | 17.44% | 3 |
| P15 | 7617 | 31.398 | 27.581 | 12.16% | 3 |
| P16 | 8050 | 31.094 | 27.412 | 11.84% | 0 |
| P17 | 9862 | 36.683 | 34.087 | 7.08% | 2 |
| P18 | 10793 | 37.338 | 34.603 | 7.33% | 6 |
| P19 | 15081 | 57.069 | 51.832 | 9.18% | 3 |
| P20 | 14101 | 51.755 | 48.330 | 6.62% | 0 |
| P21 | 18568 | 67.686 | 57.399 | 15.20% | 4 |
| P22 | 7680 | 27.072 | 25.087 | 7.33% | 2 |
| P23 | 7351 | 26.381 | 25.637 | 2.82% | 4 |
| P24 | 8326 | 32.926 | 28.078 | 14.72% | 0 |
| P25 | 8352 | 33.692 | 28.296 | 16.02% | 3 |
| P26 | 10290 | 39.865 | 35.108 | 11.93% | 3 |

The earlier index-sort-only candidate improved the aggregate by 1.68%, with small per-capture regressions. Its complete measurements remain in `performance-index-sort.json`; it is not substituted for the final candidate. The final fixed-counter and zero-log changes were then parity-tested and measured afresh. Host timings varied between rounds, so only within-round paired comparisons support the stated improvement.

These measurements establish a computation improvement on these frozen pools. The runtime adds at most one 260-byte read per band member (0–6 in these captures); real-target end-to-end latency and future ambiguous-band sizes remain unmeasured.

## Validation and reproduction

All 53 relevant tests pass, including native score parity, typed-feature edge
cases, missing versus zero observations, actual binary truth membership,
held-out-label mutation isolation, context failure and cancellation, real CER
isolated block reads on disposable owned test processes, write/readback/stop,
ambiguous and empty pools, and a complete 9,001-candidate integration test.
No user application is used for those integration tests.

Fresh verified snapshot extraction reproduced the complete context study and
the final coefficients exactly. Original input content hashes and modification
times were checked before and after both extractions. Native final-model replay
agrees on every eligible capture. Raw windows, candidate identities and feature
caches remain local; the committed evidence contains aggregate metrics, model
coefficients and provenance hashes.

Install the optional research dependencies with `pip install -e ".[research,test]"`.
Build the baseline native scorer from the fixed baseline commit, and build this
branch with `src/Build-CerId1.ps1 -BuildTests -OutputDirectory <candidate-build>`.
Use the versioned CER distribution's `sdk/python/cer_snapshot.py` to verify and
extract the original local captures:

```powershell
$env:PYTHONPATH = 'src'
python -B src/id1/offline_study.py --reports <original-reports> --sdk <cer_snapshot.py> --driver <baseline-score-driver> --output <private-cache>
python -B src/id1/fit_choice.py --data <private-cache> --output <first-refit.json>
python -B src/id1/fit_variants.py --data <private-cache> --output <variant-results.json>
python -B src/id1/context_study.py --data <private-cache> --output <context-results.json>
python -B -m id1.benchmark --data <private-cache> --baseline <timed-baseline-driver> --candidate <candidate-score-driver> --output <performance.json> --pairs 7
```

The timed baseline uses this branch's diagnostic driver compiled with
`ID1_BASELINE_DRIVER` against the immutable baseline scorer/header; the macro
removes all refinement calls. Both builds use the same MSVC toolchain and
`/O2 /MT /fp:strict`. Set `ID1_SCORE_DRIVER`, `ID1_RUNTIME_DRIVER`, `ID1_DLL` and
`ID1_NATIVE_TESTS=1` to run `tests/test_id1_cpp.py`, `tests/test_id1_context.py`,
`tests/test_id1_runtime.py` and `tests/test_id1_native.py`.

## Remaining limits

The effective model-development sample is five process groups. Nearby captures
within a group are correlated, and different processes can still share the same
application/template distribution. Repeated hypothesis development further
limits generalization claims. A fresh labeled, truth-in-pool collection should
evaluate this frozen model without refitting before considering promotion.

The two unaligned truths still require a separate scan-alignment decision and
performance study. The old capture without region metadata needs a new valid
capture to support complete replay. On a live target, an additional context read
can fail at a region boundary or observe a changed value; these cases stop before
writing. Band size has no arbitrary cap, so a highly ambiguous new population
can need more context reads than the 0–6 observed here. Live end-to-end scan and
read latency on the user's target has not been established by this offline study.
