"""Nested process-group selection with the existing ID1 observations.

Optional research dependencies: NumPy and SciPy. Neither enters native ID1.
SPDX-License-Identifier: GPL-3.0-only
"""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
from time import perf_counter

import numpy as np
from scipy.optimize import minimize
from scipy.special import logsumexp

from mvp0_residual_rank import FEATURE_NAMES

SPECS = [("frozen", 0.0)] + [(kind, ridge) for kind in
         ("linear_geometry", "linear_combined", "quadratic_geometry") for ridge in (0.1, 0.01, 0.001)]


def load(directory):
    populations = []
    for path in sorted(Path(directory).glob("P*.json.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            data = json.load(stream)
        if data["reference"] is None:
            continue
        rows = data["ranked"]["rows"]
        populations.append(dict(name=data["evidence"]["id"], group=data["evidence"]["group"],
                                scores=np.array([r["score"] for r in rows], dtype=float),
                                rows=np.array([r["features"] for r in rows]),
                                reference=data["reference"],
                                baseline=np.array([r["model"] for r in rows])))
    return populations


def statistics(p, kind):
    scores, rows, ref = p["scores"], p["rows"], p["reference"]
    indices = scores >= scores.max() - 12
    indices[ref] = True
    x = rows if kind == "linear_combined" else rows[:, 13:]
    if kind == "quadratic_geometry":
        x = np.concatenate((x, 4 * x * (1 - x)), axis=1)
    return (scores[indices] - scores[ref]) / 8, x[indices] - x[ref]


def fit(populations, spec, stats):
    kind, ridge = spec
    counts = Counter(p["group"] for p in populations)
    sessions = [(stats[p["name"], kind], 1 / (len(counts) * counts[p["group"]])) for p in populations]
    width = sessions[0][0][1].shape[1]

    def objective(weights):
        loss, grad = ridge * np.dot(weights, weights) / 2, ridge * weights
        for (offset, x), weight in sessions:
            logits = offset + x @ weights
            normalizer = logsumexp(logits)
            loss += weight * normalizer
            grad += weight * (np.exp(logits - normalizer) @ x)
        return loss, grad

    result = minimize(objective, np.zeros(width), jac=True, method="L-BFGS-B",
                      options=dict(maxiter=3000, maxls=50, gtol=1e-8, ftol=1e-15))
    gradient = float(np.abs(result.jac).max())
    if not result.success or gradient > 1e-6:
        raise ArithmeticError(f"fit failed: {result.message}, gradient={gradient}")
    linear, quadratic = np.zeros(86), np.zeros(86)
    if kind == "linear_combined":
        linear[:] = result.x
    elif kind == "linear_geometry":
        linear[13:] = result.x
    else:
        linear[13:] = result.x[:73] + 4 * result.x[73:]
        quadratic[13:] = -4 * result.x[73:]
    return dict(spec=list(spec), linear=linear.tolist(), quadratic=quadratic.tolist(),
                feature_names=list(FEATURE_NAMES), temperature=8.0, competitor_window=12.0,
                weighting="equal_process_group", iterations=result.nit,
                gradient_max=gradient, objective=float(result.fun))


def metrics(values, reference):
    score = values[reference]
    above = int(np.count_nonzero(values > score + 1e-10))
    equal = int(np.count_nonzero(np.abs(values - score) <= 1e-10))
    leading = int(np.count_nonzero(values.max() - values <= 1e-10))
    return dict(unique_top1=above == 0 and equal == 1, rank_interval=[above + 1, above + equal],
                leader_count=leading, margin=float(score - np.max(np.delete(values, reference))))


def evaluate(directory, output):
    populations = load(directory)
    groups = sorted({p["group"] for p in populations})
    kinds = {spec[0] for spec in SPECS if spec[0] != "frozen"}
    stats = {(p["name"], kind): statistics(p, kind) for p in populations for kind in kinds}
    models, evaluations = {}, {}
    fit_evidence = []

    def evaluate_fold(train_groups, test_group, spec):
        key = (tuple(train_groups), spec)
        cache_key = (*key, test_group)
        if cache_key in evaluations:
            return evaluations[cache_key]
        assert test_group not in train_groups
        if spec[0] != "frozen" and key not in models:
            start = perf_counter()
            training = [p for p in populations if p["group"] in train_groups]
            models[key] = fit(training, spec, stats)
            fit_evidence.append(dict(training_groups=list(train_groups),
                                     training_captures=[p["name"] for p in training],
                                     model=models[key], seconds=perf_counter() - start))
        records = []
        for p in populations:
            if p["group"] != test_group:
                continue
            if spec[0] == "frozen":
                values = p["baseline"]
            else:
                model = models[key]
                values = p["scores"] / 8 + p["rows"] @ np.array(model["linear"])
                if spec[0] == "quadratic_geometry":
                    values += (p["rows"] ** 2) @ np.array(model["quadratic"])
            records.append(dict(id=p["name"], group=test_group, **metrics(values, p["reference"])))
        evaluations[cache_key] = records
        return records

    def correct(records):
        return sum(r["unique_top1"] for r in records) / len(records)

    fixed = {str(spec): [] for spec in SPECS}
    nested = []
    for group in groups:
        train = [g for g in groups if g != group]
        inner = []
        for spec in SPECS:
            fixed[str(spec)].extend(evaluate_fold(train, group, spec))
            accuracy = sum(correct(evaluate_fold([g for g in train if g != inner_group], inner_group, spec))
                           for inner_group in train) / len(train)
            inner.append(accuracy)
        chosen = SPECS[max(range(len(SPECS)), key=lambda i: inner[i])]
        rows = evaluate_fold(train, group, chosen)
        nested.append(dict(excluded_group=group, chosen=list(chosen), inner_group_accuracy=inner, rows=rows))
        print(group, chosen, sum(r["unique_top1"] for r in rows), len(rows), flush=True)
    scores = [sum(correct([r for r in fixed[str(spec)] if r["group"] == g]) for g in groups) / len(groups) for spec in SPECS]
    chosen = SPECS[max(range(len(SPECS)), key=lambda i: scores[i])]
    final_model = None if chosen[0] == "frozen" else fit(populations, chosen, stats)
    result = dict(schema="id1-nested-group-choice/v1", specs=SPECS, groups=groups,
                  fixed_group_accuracy=scores, fixed=fixed, nested=nested,
                  final_choice=chosen, final_model=final_model, fits=fit_evidence)
    Path(output).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    for spec, accuracy in zip(SPECS, scores):
        print(spec, sum(r["unique_top1"] for r in fixed[str(spec)]), round(accuracy, 5), flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    evaluate(args.data, args.output)
