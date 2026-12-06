"""Group-excluded development of fixed native ID1 coefficients (offline only).

Uses the existing geometry and choice loss, with equal process-group weight.
SPDX-License-Identifier: GPL-3.0-only
"""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from math import exp, fsum, log
from pathlib import Path
from time import perf_counter

from mvp0_choice_rank import _choice_statistics
from mvp0_residual_rank import COMPONENTS, FEATURE_NAMES, TEMPERATURE, COMPETITOR_WINDOW
from mvp0_residual_study import metrics


def fit(training, ridge=0.1):
    if not training or ridge <= 0:
        raise ValueError("nonempty training and positive ridge required")
    counts = Counter(p["group"] for p in training)
    statistics = [_choice_statistics(p["scores"], p["rows"], p["reference"]) for p in training]
    width = len(FEATURE_NAMES) - len(COMPONENTS)
    active = [j for j in range(width) if any(abs(row[j]) > 1e-12
              for session in statistics for _, row in session)]
    sessions = [[(offset, tuple(row[j] for j in active)) for offset, row in session]
                for session in statistics]
    sample_weights = [1 / (len(counts) * counts[p["group"]]) for p in training]

    def objective(weights, gradient=True):
        loss = ridge * fsum(w * w for w in weights) / 2
        grad = [ridge * w for w in weights] if gradient else None
        for session, sample_weight in zip(sessions, sample_weights):
            logits = [offset + fsum(w * x for w, x in zip(weights, row)) for offset, row in session]
            maximum = max(logits)
            values = [exp(x - maximum) for x in logits]
            total = fsum(values)
            loss += sample_weight * (maximum + log(total))
            if gradient:
                for value, (_, row) in zip(values, session):
                    probability = sample_weight * value / total
                    for j, x in enumerate(row):
                        grad[j] += probability * x
        return loss, grad

    weights = [0.0] * len(active)
    step = 1 / ridge
    for iteration in range(1001):
        loss, grad = objective(weights)
        gradient_max = max(map(abs, grad), default=0.0)
        if gradient_max <= 1e-7 or iteration == 1000:
            break
        norm2 = fsum(g * g for g in grad)
        for _ in range(60):
            proposed = [w - step * g for w, g in zip(weights, grad)]
            new_loss, _ = objective(proposed, gradient=False)
            if new_loss <= loss - 1e-4 * step * norm2:
                weights = proposed
                step = min(1 / ridge, step * 1.5)
                break
            step /= 2
        else:
            raise ArithmeticError("choice line search failed")
    if gradient_max > 1e-7:
        raise ArithmeticError("choice fit did not converge")
    linear = [0.0] * len(FEATURE_NAMES)
    for j, w in zip(active, weights):
        linear[j + len(COMPONENTS)] = w
    return dict(feature_names=list(FEATURE_NAMES), linear=linear, temperature=TEMPERATURE,
                competitor_window=COMPETITOR_WINDOW, ridge=ridge, iterations=iteration,
                objective=loss, gradient_max=gradient_max, weighting="equal_process_group")


def predict(scores, rows, model):
    linear = model["linear"]
    return [score / TEMPERATURE + fsum(w * x for w, x in zip(linear, row))
            for score, row in zip(scores, rows)]


def load_populations(directory):
    populations = []
    for path in sorted(Path(directory).glob("P*.json.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            data = json.load(stream)
        evidence = data["evidence"]
        if data["reference"] is None:
            continue
        rows = data["ranked"]["rows"]
        populations.append(dict(name=evidence["id"], group=evidence["group"],
                                scores=[r["score"] for r in rows], rows=[r["features"] for r in rows],
                                reference=data["reference"],
                                baseline=[r["model"] for r in rows]))
    return populations


def evaluate(directory, output):
    populations = load_populations(directory)
    groups = sorted({p["group"] for p in populations})
    results = dict(schema="id1-group-choice/v1", ridge=0.1, folds=[], rows=[])
    for group in groups:
        training = [p for p in populations if p["group"] != group]
        start = perf_counter()
        model = fit(training)
        results["folds"].append(dict(excluded_group=group,
                                    training_groups=sorted({p["group"] for p in training}),
                                    training_captures=[p["name"] for p in training], model=model,
                                    fit_seconds=perf_counter() - start))
        for p in populations:
            if p["group"] != group:
                continue
            result = dict(id=p["name"], group=group,
                          baseline=metrics(p["baseline"], p["reference"]),
                          candidate=metrics(predict(p["scores"], p["rows"], model), p["reference"]))
            results["rows"].append(result)
            print(p["name"], group, result["baseline"]["rank_interval"], result["candidate"]["rank_interval"], flush=True)
    model = fit(populations)
    results["final_model"] = model
    results["resubstitution"] = [dict(id=p["name"], **metrics(predict(p["scores"], p["rows"], model), p["reference"])) for p in populations]
    Path(output).write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    evaluate(args.data, args.output)
