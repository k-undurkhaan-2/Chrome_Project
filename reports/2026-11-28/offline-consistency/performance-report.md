# Offline observation-consistency optimization

The observation checker now probes each record's declared missing keys in the
existing global word dictionary. The previous expression constructed a set and
intersected it with the dictionary, repeatedly scanning the global observations,
including for records with no missing keys. The change is one predicate and one
explanatory comment in `src/mvp0_export_loader.py`.

## Preserved behavior

For the integer-key dictionaries produced by the unchanged inventory loader,
both expressions reject exactly when a declared missing key occurs in the
global supplied-word index. The check remains at the same point, with the same
exception and message. Schema, conflicting-word, duplicate, contract-membership,
missing-observation and accounting checks are unchanged. Checksums, framing,
manifest admission, Lua scoring, resource limits and prediction are unchanged.
No records, observations, reference mappings or historical results were edited.

The intersection predicate previously required a global-word scan per mapped
record. Its replacement requires one dictionary membership probe per missing
key, with early termination on a conflict. The other validation passes remain
intact; this is not a cache or a validation bypass.

The comparison implementation is the actual loader from
`d377c637edb915b7dcf675c2794517957c5fbea1`. The frozen candidate remains
`conditional_choice_linear_ridge_0.1`, with the original coefficients and
prediction sources from `36eabba2a2cdbd4b26fc5bf09532f9eb51eb9744`.
All 23 freeze-manifest entries matched before editing. The 22 entries other
than the intentionally optimized loader still match. The historical freeze
manifest remains unchanged; the new loader digest is recorded in
[`benchmark.json`](benchmark.json), alongside the original digest.

## Real-data measurements

The existing 20 development/evaluation captures supplied 215,228 occurrences.
Fifteen captures completed, covering all 111,526 eligible candidates. Five
retained their original conflicting-observation rejection. The three previously
conditional development captures retained their ordinary replay rejection and
the established conditional route. Two earlier diagnostic captures also retained
their observation-check results: one acceptance and one conflict rejection.

For all 15 completed captures, every returned feature row, baseline score,
reference index and frozen prediction score matched exactly. All 20 capture
dispositions, counts, routes, rejection messages and prediction metrics matched.
The hashes and modification times of all 89 original input files, including
sidecars, reservations, the mapping and earlier diagnostic files, were unchanged.

The paired benchmark used the original unmodified records for D02, D05 and N02.
N02 includes 92 declared unavailable observations. Each version received one
discarded warm-up, followed by three measured runs in alternating version order
(before/after, after/before, before/after), in the same Python process and on the
same record objects. Only `_check_replay_records` is inside this timing boundary.
Inventory loading, disk IO, Lua evaluation and prediction are excluded.

| Capture | Supplied occurrences | Before median | After median | Ratio |
| --- | ---: | ---: | ---: | ---: |
| D02 | 11,283 | 7,960.65 ms | 66.89 ms | 119.01x |
| D05 | 12,935 | 10,323.55 ms | 84.88 ms | 121.63x |
| N02 | 9,878 | 6,916.27 ms | 79.25 ms | 87.27x |

A separate profile of D02 attributed 8.348 of 8.585 seconds to the old
intersection calls (11,283 calls). Profiling is diagnostic and is excluded from
the paired timing results.

One complete `load_development` pass across the 20 captures took 215.805 seconds
before and 26.004 seconds after. This boundary includes input fingerprinting,
inventory reads, validation (including ordinary replay's repeated check), Lua
full-population scoring, feature extraction, independent mapping joins and
cleanup; it excludes frozen-model prediction. These are descriptive single-pass
measurements, not a controlled end-to-end speedup estimate. The old process
imported the original checker before the edit. The paired benchmark separately
loaded that exact historical source from Git in memory.

Environment: Windows, Python 3.14.3, Lupa 2.8, Lua 5.4, unchanged 256 MiB Lua
allocator limit. All individual measurements and exact boundaries are retained
in `benchmark.json`. No synthetic samples supply reliability or performance
evidence. No native operation, production integration or native-performance
measurement was performed, and these numbers imply no native speedup.

## Validation and disposition

The existing offline export, population, collector, screening and ranking tests
are used without adding or modifying test programs. The exact regression result
is recorded in `benchmark.json`. These fixtures check software behavior; they
are separate from the real-data equivalence and timing evidence above.

The raw records, mappings, temporary population cache and runtime test/profile
logs remain private and uncommitted. Only the focused loader change and anonymous
benchmark report are published. No new interface, validation framework, dataset
transformation, model replacement, release or version tag is introduced.

No new version tag recommended: this is an offline implementation improvement
with unchanged predictions, not a newly validated identification model.
