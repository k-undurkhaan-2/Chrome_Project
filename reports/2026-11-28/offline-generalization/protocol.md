# Fixed feature ablations and group-excluded development

This bounded offline study follows the observation-check optimization in
`6d1beb887f634b0cfb400e7b75e265b0a8005016`. It uses the existing 20 authorized
real frozen captures, immutable reference mapping and unchanged ranking modules.
No new test program, interface, validation framework or acquisition is needed.
The existing frozen model and all historical evidence remain unchanged.

## Question and fixed alternatives

Absolute logarithmic distances and alignment indicators may carry structure
that transfers poorly between captures. Test whether removing either channel
family improves unique identification and transfer while retaining the existing
within-row normalized geometry. This is a hypothesis, not an established cause
of the historical failures. Do not design a rule around one failing address,
specific observation value or session identity.

Before evaluating outcomes, fix these four alternatives:

1. `full`: the existing linear conditional-choice specification, ridge 0.1.
2. `without_log_distance`: set the 21 `log_distance_` columns to zero in training
   and prediction; keep all other columns unchanged.
3. `without_alignment`: set the 14 `aligned4_` / `aligned8_` columns to zero.
4. `relative_geometry`: apply both removals, retaining missingness, zero
   indicators, normalized pairwise distances, front/tail spans and contrast.

All alternatives use the existing feature dimensions, `fit_choice` and
`predict_choice`, baseline/8 offset, 12-point training competitor window,
equal-capture training objective, ridge 0.1, linear representation, convergence
criterion and tie tolerance. No hyperparameter search, new features, raw values,
addresses, identity predictors or reference templates are introduced. Removal
means masking already extracted feature columns in transient memory; it does
not alter the original observations or treat a missing observation as a word.
Prediction scores every eligible candidate, including those outside the
training competitor window. Labels are used only for training on included
captures and for assessing preserved predictions on excluded captures.

## Evidence and exclusions

The 20 captures supplied 215,228 occurrences. Fifteen are computable, with
111,526 eligible candidates; D07, D10, N01, N03 and N05 retain their original
conflict rejections and remain unknown. Existing ordinary and conditional
routes stay distinct. The earlier diagnostic captures are outside this study.

There are 19 recorded date/PID groups, 14 with computable captures. N08 and N09
share one recorded group and were previously identified by the maintainer as
reloads of the same process. Exclude both together. Distinct PID/date groups
do not establish statistical independence; grouping is a conservative leakage
control. Training remains equally weighted per capture, so this two-capture
group has two contributions when included. Do not count those as two proven
independent process trials.

Run these fixed comparisons:

- Leave one recorded process group out: fit only on other groups, then predict
  every computable capture in the excluded group. Report both capture-level
  unique Top-1 and groups with every computable capture correct.
- Train on the eight computable D captures and predict the seven computable N
  captures; separately train on N and predict D. Neither cohort contributes
  labels, feature selection or fitted statistics to its own prediction model.
- Apply the unchanged frozen model as a reference only. Its D outcomes are
  resubstitution because D supplied its training data. The full D-to-N refit
  must reproduce the frozen coefficients and N predictions exactly.

Use the existing population extraction and assessment functions. Reuse only
the local population cache whose every feature and baseline score was verified
against both raw replays during the preceding performance change. Verify the
original input fingerprints and frozen model/source identities again at exit.
Store only anonymous aggregate/fold metrics in the dated report directory;
original inputs, labels and temporary caches remain private.

## Decision rule and interpretation

Unique correct Top-1 is primary. Ties are unresolved, incorrect unique leaders
remain errors, and uncomputed captures are neither successes nor proven
prediction failures. Reference ranks and margins are supplementary only.
Report every predeclared alternative and all 20 planned captures, including
unknowns. Overlapping folds and repeated predictions do not add independent
observations. All captures have previously observed outcomes: these are
development diagnostics, not a new blind validation cohort.

An ablation merits consideration for a subsequent frozen research candidate
only if it strictly improves both capture-level and all-captures-correct
group-level outcomes over the refitted full specification, introduces no
regression on any excluded group that full identifies correctly, and does not
regress in either direction of cohort transfer. All fits must converge. If
these conditions are not met, retain the frozen comparator and record the
negative or mixed result; do not select an ablation by resubstitution, average
rank, or one favorable capture. Even satisfying this rule cannot demonstrate
external reliability without genuinely independent evidence.

No live operations, production integration, source/model overwrite, original
data modification, historical-evidence rewrite, tag or release is part of this
study. This protocol is signed and pushed before the new alternatives are
evaluated. Results will be committed separately after their interpretation.
