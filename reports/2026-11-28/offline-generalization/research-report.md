# Group-excluded feature-ablation findings

**Decision: retain the existing frozen model as the comparison baseline.**
None of the three predeclared feature removals improves genuine unique first
identification on these reused captures. Removing logarithmic distances loses
an additional capture and worsens reverse cohort transfer. Removing alignment
indicators changes scores without improving the identification outcomes.

The four alternatives and decision rule were signed, pushed and independently
verified in `75d18428028809482f8ce9ee5081a40d6a35284b` before evaluating them.
See [`protocol.md`](protocol.md) for the fixed method and
[`results.json`](results.json) for every fold, exclusion, metric and fit diagnostic.
No candidate parameters, feature definition, source module or original evidence
were overwritten during this study.

## Identification and transfer

All models use the existing linear conditional-choice solver, ridge 0.1,
baseline/8 offset, 12-point training window and complete eligible prediction
populations. The ablations mask 21 logarithmic-distance columns, 14 alignment
columns, or both, in transient training and prediction feature rows. There is
no threshold tuning, new feature, address predictor or selection by average rank.

| Specification | Group-excluded correct captures | Groups with every capture correct | D-to-N transfer | N-to-D transfer |
| --- | ---: | ---: | ---: | ---: |
| Full existing specification, refitted with exclusion | 10/15 | 9/14 | 6/7 | 4/8 |
| Without logarithmic distances | 9/15 | 8/14 | 6/7 | 3/8 |
| Without alignment indicators | 10/15 | 9/14 | 6/7 | 4/8 |
| Relative geometry, removing both families | 9/15 | 8/14 | 6/7 | 3/8 |

All computed predictions have unique leaders, so remaining computed outcomes
are incorrect unique predictions, not ties. Five original conflicting captures
remain uncomputed: D07, D10, N01, N03 and N05. In the full 20-capture accounting,
the group-excluded full specification has 10 correct, 5 incorrect and 5 unknown
outcomes. Its group accounting is 9 entirely correct, 5 not entirely correct
and 5 uncomputed groups out of 19 recorded groups. Unknowns are not silently
removed or counted as proven ranking failures.

The group-excluded full specification fails D02, D03, D08, D09 and N08.
Removing alignment preserves precisely those outcome identities. Either
ablation containing logarithmic-distance removal adds D01 as a failure and
recovers no failed capture. The same additional D01 failure appears when
training on N and predicting D. Every predeclared alternative is retained in
the result record, including these regressions.

The observations do not establish that alignment is universally redundant or
that logarithmic distance generalizes to unseen environments. They show that
these specific removals did not improve unique identification under the fixed
comparisons. A more invariant representation is not automatically a more
accurate one on these data.

## Frozen comparator and leakage controls

The unchanged frozen candidate reproduces its earlier D result, 5/8, and N
result, 6/7. D supplied its training data, so the former is resubstitution.
N outcomes were already observed before this study, so replaying them is not
new independent validation. Do not pool these two fractions into a new claim
of externally validated accuracy.

Refitting the full specification on the original eight computable D captures
reproduced the entire frozen model dictionary exactly, and every D-to-N score
equaled its frozen counterpart. This anchors the comparison to the preserved
model instead of silently substituting a newly selected baseline.

Group-excluded results use newly fitted versions of each fixed specification;
they are distinct from applying the all-D frozen coefficients. D09's failure
under group exclusion and N-to-D transfer, despite its prior frozen result,
reinforces the already documented fitting instability. The fixed directional
comparison is asymmetric: 6/7 on N when trained on D, versus 4/8 on D when
trained on N. These differences are descriptive and do not identify a cause.

N08 and N09 were excluded together in every relevant fold. All training-capture
lists are recorded, and the excluded captures never contribute their labels or
statistics to their own fit. Distinct date/PID groups are not proof of process
independence. Training remains equally weighted per capture, as predeclared;
the paired group contributes twice when included. Overlapping folds, directional
tests and repeated scores do not increase the number of independent samples.

## Validation and disposition

All 64 fits converged using the existing solver tolerance: four specifications
times 14 excluded groups and two directional fits. Outcomes were computed from
the previously verified raw-replay cache of all 111,526 eligible candidates.
Each cached population's exact digest was checked before use. All 89 original
input hashes and modification times, the frozen model and the 22 unmodified
freeze-manifest entries were checked again at completion. The optimized loader
remains the separately verified performance change; this study changes no source.

The existing 830-test offline regression run for that preceding change remains
applicable to the unchanged algorithm modules. No tests or validation framework
were added, and no additional software regression run is claimed for this
report-only study. Its direct checks cover grouping, exclusion, population
identity, frozen-fit reproduction, convergence, metric accounting and input
preservation. No synthetic sample is counted as reliability evidence.

None of the ablations satisfies the predeclared requirement for strictly better
capture and group identification without group or directional-transfer
regressions. No ablated model is promoted or frozen as a replacement. Retain
the original comparator and these unsuccessful results. The remaining research
problem is accurate separation of the persistent failing captures without
losing performance across groups, not an improvement in average reference rank.
The present reused data cannot establish a new external reliability claim.

No live operation, new capture, production integration, native-performance
claim, mainline merge, release or tag was performed.

No new version tag recommended: the study supplies negative and stability
evidence, with no justified replacement model or independent validation milestone.
