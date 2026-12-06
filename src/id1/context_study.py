"""Exploratory context reranking with nested process-group exclusion.

Context is typed structure, never absolute addresses or raw reference templates.
SPDX-License-Identifier: GPL-3.0-only
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from math import isfinite
from pathlib import Path
import struct

import numpy as np
from scipy.optimize import minimize
from scipy.special import logsumexp

OFFSETS = tuple(i for i in range(-128, 129, 4) if i)
KINDS = ("missing", "zero", "one", "small_uint", "aligned_uint", "unit_float", "moderate_float")
FEATURE_NAMES = tuple(f"{offset}:{kind}" for offset in OFFSETS for kind in KINDS)
SPECS = (None, 10.0, 1.0, 0.1)


def features(words):
    if len(words) != len(OFFSETS):
        raise ValueError("invalid context width")
    row = []
    for w in words:
        if w is not None and (type(w) is not int or not 0 <= w < 2**32):
            raise ValueError("invalid context word")
        f = None if w is None else struct.unpack("<f", struct.pack("<I", w))[0]
        row.extend((w is None, w == 0, w == 1,
                    w is not None and 0 < w <= 65535,
                    w is not None and w > 65535 and w % 4 == 0,
                    f is not None and isfinite(f) and 0 < f <= 1,
                    f is not None and isfinite(f) and 1 < abs(f) <= 10000))
    return tuple(float(v) for v in row)


def fit(training, ridge):
    counts = Counter(p["group"] for p in training)
    sessions = [(p["scores"] - p["scores"][p["reference"]],
                 p["features"] - p["features"][p["reference"]],
                 1 / (len(counts) * counts[p["group"]])) for p in training]

    def objective(weights):
        loss, grad = ridge * np.dot(weights, weights) / 2, ridge * weights
        for offset, x, weight in sessions:
            logits = offset + x @ weights
            normalizer = logsumexp(logits)
            loss += weight * normalizer
            grad += weight * (np.exp(logits - normalizer) @ x)
        return loss, grad

    result = minimize(objective, np.zeros(len(FEATURE_NAMES)), jac=True, method="L-BFGS-B",
                      options=dict(maxiter=3000, maxls=50, gtol=1e-8, ftol=1e-15))
    if not result.success or max(abs(result.jac)) > 1e-6:
        raise ArithmeticError("context fit failed")
    return dict(ridge=ridge, weights=result.x.tolist(), feature_names=FEATURE_NAMES,
                iterations=result.nit, gradient_max=float(max(abs(result.jac))),
                objective=float(result.fun), frozen_band=2.0, weighting="equal_process_group")


def outcome(p, model):
    scores = p["scores"] if model is None else p["scores"] + p["features"] @ np.array(model["weights"])
    ref = p["reference"]
    if ref is None:
        return dict(id=p["id"], group=p["group"], unique_top1=False,
                    rank_interval=None, margin=None, truth_outside_band=True)
    above = int(np.count_nonzero(scores > scores[ref] + 1e-10))
    equal = int(np.count_nonzero(abs(scores - scores[ref]) <= 1e-10))
    return dict(id=p["id"], group=p["group"], unique_top1=above == 0 and equal == 1,
                rank_interval=[above + 1, above + equal],
                margin=float(scores[ref] - max(np.delete(scores, ref), default=-np.inf)) if len(scores) > 1 else None)


def evaluate(directory, output):
    populations = []
    for path in sorted(Path(directory).glob("P*-context.json")):
        d = json.loads(path.read_text())
        d["scores"] = np.array([r["model"] for r in d["rows"]])
        d["features"] = np.array([features(r["words"]) for r in d["rows"]])
        populations.append(d)
    groups = sorted({p["group"] for p in populations})
    models, predictions, fits = {}, {}, []

    def evaluate_fold(train, test, ridge):
        key = (tuple(train), ridge)
        if (key, test) in predictions:
            return predictions[key, test]
        assert test not in train
        if ridge is not None and key not in models:
            selected = [p for p in populations if p["group"] in train and p["reference"] is not None]
            models[key] = fit(selected, ridge)
            fits.append(dict(training_groups=train, training_captures=[p["id"] for p in selected], model=models[key]))
        rows = [outcome(p, models.get(key)) for p in populations if p["group"] == test]
        predictions[key, test] = rows
        return rows

    def accuracy(rows):
        return sum(r["unique_top1"] for r in rows) / len(rows)

    fixed = {str(s): [] for s in SPECS}
    nested = []
    for group in groups:
        train = [g for g in groups if g != group]
        inner = []
        for ridge in SPECS:
            fixed[str(ridge)].extend(evaluate_fold(train, group, ridge))
            inner.append(sum(accuracy(evaluate_fold([g for g in train if g != other], other, ridge)) for other in train) / len(train))
        chosen = SPECS[max(range(len(SPECS)), key=lambda i: inner[i])]
        rows = evaluate_fold(train, group, chosen)
        nested.append(dict(excluded_group=group, chosen=chosen, inner_group_accuracy=inner, rows=rows))
        print(group, chosen, sum(r["unique_top1"] for r in rows), len(rows), flush=True)
    scores = [sum(accuracy([r for r in fixed[str(s)] if r["group"] == g]) for g in groups) / len(groups) for s in SPECS]
    chosen = SPECS[max(range(len(SPECS)), key=lambda i: scores[i])]
    final = None if chosen is None else fit([p for p in populations if p["reference"] is not None], chosen)
    result = dict(schema="id1-context-study/v1", specs=SPECS, fixed=fixed, groups=groups,
                  fixed_group_accuracy=scores, nested=nested, final_choice=chosen,
                  final_model=final, fits=fits,
                  resubstitution=[outcome(p, final) for p in populations])
    Path(output).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print('Fixed:',[(s,sum(r['unique_top1'] for r in fixed[str(s)])) for s in SPECS], flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    evaluate(args.data, args.output)
