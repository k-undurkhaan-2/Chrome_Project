# Lua computation and CE host performance

One measured allocation optimization was delivered in signed commit
[`56b0552`](https://github.com/k-undurkhaan-2/Chrome_Project/commit/56b0552578293c332b0c505a3e8c1f7b439f42a8),
on the research branch, directly after `bf42cf5`. The baseline feature analyzer
now constructs text chunks only after its existing text classification succeeds.
Previously it constructed and discarded these tables for every nonzero readable
field, including fields whose chunks could never contribute to the result.
Classification, consumed chunks, scores, ranking, reports and integrity checks
are unchanged. The existing source-policy regression permits only this exact
transformation against its immutable historical reference.

GitHub independently returned the expected SHA, parent, two changed files and
signature `verified=true`, `reason=valid`. No native runner, installed CT,
configuration, model coefficients or production integration was changed.

## Inputs, identity and method

The existing 20 authorized real frozen captures contain 215,228 supplied
occurrences. Fifteen remain computable, covering 111,526 eligible candidates;
D07, D10, N01, N03 and N05 retain their conflicting-observation rejection.
D01, D04 and D06 retain the established conditional frozen-table route and
ordinary replay rejection. All 89 original input files, including the independent
mapping and earlier diagnostic inputs, retain their content hashes and mtimes.

N02, N10 and D05 were selected before timing as the smallest, median and largest
previously computable populations: 5,054, 7,343 and 11,091 eligible candidates.
Each embedded comparison used one discarded warm-up per version, followed by
five alternating-order pairs in fresh Lupa runtimes, run serially. The existing
256 MiB Lua allocator ceiling was retained. The machine is Windows 11 build
22631, Intel family 6/model 151, 12 logical CPUs, Python 3.14.3, Lupa 2.8, Lua
5.3/5.4. Host load, CPU frequency and affinity were not controlled.

The frozen model remains `conditional_choice_linear_ridge_0.1` from
`36eabba2a2cdbd4b26fc5bf09532f9eb51eb9744`. The pre-existing local pure Lua
predictor was measured without modification or publication as a new interface.
Its identity, coefficient-file identity, source hashes, individual measurements,
spreads, CPU times and diagnostic profiles are in
[`measurements.json`](measurements.json). No fitting or model selection occurred.

## Paired complete offline baseline

This boundary is the entire existing offline `run`: Lua record validation,
isolated module loading, collection, baseline feature analysis/scoring, cohort
context, sorting, recommendation, full report and completion checks. It excludes
disk admission/runtime setup, frozen-model prediction and output hashing.

| Runtime | Capture | Before median ms | After median ms | Change |
| --- | --- | ---: | ---: | ---: |
| Lua 5.3 | N02 | 685.72 | 650.82 | 5.1% lower |
| Lua 5.3 | N10 | 949.04 | 836.66 | 11.8% lower |
| Lua 5.3 | D05 | allocation failure | allocation failure | unresolved |
| Lua 5.4 | N02 | 609.29 | 555.77 | 8.8% lower |
| Lua 5.4 | N10 | 876.43 | 824.45 | 5.9% lower |
| Lua 5.4 | D05 | 1,310.68 | 1,327.99 | 1.3% higher |

D05's complete Lua 5.4 result shows no demonstrated end-to-end improvement:
before ranged 1,292.53–1,366.77 ms and after 1,278.23–1,440.79 ms. Lua 5.3
N02 was also noisy, including one 1,211.23 ms after run. These are descriptive
paired medians, not confidence intervals or promises about another host.
Every planned Lua 5.3 D05 run failed at the final report concatenation under
the unchanged allocator ceiling; no partial result or enlarged limit was used.

## Measured hotspot and allocation

Diagnostic function wrappers and instruction sampling identify baseline feature
analysis as the largest component. In the original Lua 5.3 N02/N10 profiles,
feature extraction took 320.73/394.75 ms, base scoring 84.01/105.79 ms,
ranking 136.43/193.86 ms and report construction 119.59/178.39 ms. Those figures
contain profiler overhead and are not substituted for the paired timings.
Ranking includes context, adjustments and sort; these intervals must not be
added to their containing baseline interval.

An additional allocation diagnostic processed every candidate in 128-row blocks,
stopping GC within each block and collecting between blocks. This isolates
active baseline feature extraction and cumulative temporary allocation; it does
not represent normal GC scheduling, peak memory or retained memory.

| Capture | Feature median before → after ms | Reduction | Cumulative allocation before → after MiB | Text-chunk calls before → after |
| --- | ---: | ---: | ---: | ---: |
| N02 | 198.38 → 183.14 | 7.7% | 75.67 → 72.02 | 16,798 → 654 |
| N10 | 274.93 → 261.93 | 4.7% | 106.44 → 101.08 | 24,635 → 802 |
| D05 | 410.67 → 358.59 | 12.7% | 156.57 → 148.43 | 37,213 → 876 |

The change avoids 96–98% of these helper calls and 3.65–8.15 MiB of cumulative
temporary allocation. It does not remove the dominant retained feature trees
or the complete report. Report output remains 11,493,133, 16,704,507 and
25,201,079 bytes for these three captures.

The other phases remain material. Their after-version medians, measured as
separate intervals without the profiler, are:

| Runtime/capture | Model input tables ms | Frozen 86-feature construction ms | Prediction ms | Leaders + full sort ms | Separate full GC ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Lua 5.3 / N02 | 13.60 | 77.01 | 125.75 | 4.90 | 35.15 |
| Lua 5.3 / N10 | 16.15 | 96.90 | 173.89 | 6.72 | 60.23 |
| Lua 5.4 / D05 | 26.89 | 110.47 | 207.20 | 10.41 | 66.09 |

Prediction includes the original dense-array, dimension and finite-number
checks and compensated arithmetic. Normal GC is already included in the timed
phases; the explicit full collection is an additional diagnostic, not an
additive breakdown of that GC. Input setup measurements include disk admission,
source loading and interpreter creation, so they are not used to claim a
preparation speedup. Python wall and process CPU clocks are recorded separately;
short Windows CPU intervals are quantized and sometimes report zero.

A prior attempt to concatenate reports per candidate was rejected and reverted.
Its single descriptive Lua 5.4 D05 pair changed 1,146.83 to 1,123.04 ms, within
observed variation, while allocator usage at return increased from 193.28 to
213.74 MiB. It did not resolve the Lua 5.3 report-allocation failure.

## Actual CE host observations

A separate hidden CE 7.6 process executed only the validated local table copies.
Its opened-process ID remained zero. Existing CE windows and the installed
product table were not operated. The probe used a 10,000-instruction observation
hook, a 30-second call budget and a 180-second child watchdog. Sleeping about
200 ms advanced CE `os.clock()` by 209 ms: it is a wall clock here, not a CPU
clock. These measurements must not be described as isolated Lua CPU time.

N02 and N10 completed a warm-up and three alternating measured pairs:

| Capture | CE baseline before → after ms | After frozen features ms | After prediction ms | After baseline ranking ms | After report ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| N02 | 4,225 → 3,979 | 606 | 1,341 | 711 | 781 |
| N10 | 5,271 → 5,219 | 754 | 1,857 | 926 | 1,030 |

The ranking and report columns are inside baseline, not additional costs.
Row-at-a-time feature construction plus prediction, matching the existing
predictor's singleton-call shape, separately took after medians 1,981/2,635 ms;
it exactly reproduced batch predictions. This excludes native checkpoints and
the initial words/components conversion.

For a closer instrumentation comparison, embedded Lua 5.3 was also measured
with the same memory/time-hook logic. Its after baseline medians were
725.64/985.89 ms, versus CE's 3,979/5,219 ms. The CE setup was substantially
slower, but this study does not separate the Lua library build, host
synchronization, allocator/GC, and host load contributions. There is no claim
that the entire difference is scheduling or that it predicts native speedup.
All 12,397 prediction values across N02/N10 were binary64-identical between CE
and embedded Lua and between source revisions.

CE's Lua-level memory observation is **not** the embedded runtime's hard
allocator limit. D05's baseline warm-up was rejected by the 256 MiB observation
budget at a hook reporting 309.112 MiB. The exact allocation responsible was
not captured.
The batch then reached the 180-second watchdog and was stopped. Remaining D05
CE comparisons were not completed. These samples are not exact peaks, and a
C allocation can overshoot the observation threshold. No allocator limit was
increased; the embedded comparisons retained their original hard ceiling.

A separate bounded CE timer control used only N10's anonymous population count
(11,476 loop iterations), batches of 256 and a requested 50 ms timer. One warm-up
was discarded. Three runs each required 45 callbacks and took
**2,751, 2,751 and 2,759 ms** from the first callback to completion, with only
0–2 ms accumulated inside `coroutine.resume` at millisecond clock resolution.
There were 44 resume gaps: the observed interval was about 62.5–62.7 ms, versus
50 ms requested. Time outside resume includes event dispatch and callback
bookkeeping as well as waiting; it is not a measured CPU-idle interval.

## Native timing boundaries and unresolved costs

Read-only inspection of the actual local ID1 source establishes:

- `algorithm_compute_ms` starts at the timer tick that observes scan completion,
  before FoundList initialization, and ends when the ranking coroutine finishes.
  It includes collection/reads, table preparation, baseline analysis, full
  reporting, model features/prediction, model ranking and coroutine waits.
- `scan_and_rank_ms` starts after `openProcess`, before scan creation. It also
  includes scanning and the delay before its completion is observed. Attachment
  time itself is outside this counter.
- The existing timer requests 50 ms. The default checkpoint policy yields at
  256 operations or a 10 ms slice, with checkpoints around supplied/read paths
  and model loops. The actual number of resumes, native read costs and
  main-thread event-loop delays in the reported application runs remain unknown.

The prompt's prior 20-run application summary (14 reported functional successes,
six failures, median `algorithm_compute_ms` 55,000 ms and `scan_and_rank_ms`
55,648 ms) remains external evidence. It was not reproduced or independently
remeasured here. Neither the offline improvement nor the timer control converts
those figures into a native speedup estimate.

The optional Chrome control was omitted: CE timers and supplied Lua tables
directly answer this study's questions. A page would add a different VM and
would not establish process-memory-layout equivalence.

## Equivalence, validation and disposition

All 20 dispositions matched. All 111,526 eligible results across the 15 completed
captures matched complete canonical digests for ranked fields, baseline scores,
features, predictions, leaders/full order, collection/filter information,
identities and recommendations; full report bytes matched. Only existing
collection/filter timing fields were excluded. Five original conflicts remain
uncomputed, rather than being repaired or removed from accounting.

The initial digest measurement accumulated temporary serialization allocations
after successful evaluations. Bounded streaming and explicit collection outside
the measured intervals completed the comparisons without changing algorithm
inputs, checks or resource limits. Those diagnostic failures remain in local
measurement records.

The existing affected regression suite passed **830 tests**. Two existing frozen
predictor checks were additionally invoked against checksum-verified frozen
Python definitions: all 86 coefficients matched binary64 exactly; 262 feature
cases had maximum feature error `1.11e-16` and combined prediction error
`8.88e-16`. This is software equivalence evidence, not new ranking-accuracy data.

Temporary measurement scripts, raw records, binaries and runtime logs remain
local and uncommitted. No new test framework or production interface was added.
The installed CT retains SHA-256
`b5d7da11aa2a0cd4d525519fe3e621fb9ed1fd8633f5c70bdf7b0d6afe53ddfa`.

No new version tag recommended: this is a limited pure-computation improvement,
with unresolved report-memory and CE/native-host costs.
