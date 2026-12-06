"""Serial paired native ranking benchmark; excludes JSON, disk and process IO.

The native driver times rank plus optional refinement, with preloaded context.
This does not measure live CER reads, scan latency or target-side changes.
SPDX-License-Identifier: GPL-3.0-only
"""
import argparse
import gzip
import json
from pathlib import Path
from statistics import median
import subprocess

from id1.offline_study import sha256


def benchmark(data, baseline, candidate, output, pairs=7):
    if pairs < 3:
        raise ValueError("at least three paired repetitions required")
    cases = []
    for path in sorted(Path(data).glob("P*.json.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            d = json.load(stream)
        if d["reference"] is None:
            continue
        name = d["evidence"]["id"]
        context = json.loads((Path(data) / f"{name}-context.json").read_text())
        rows = []
        for row in context["rows"]:
            words = row["words"][:32] + [d["request"]["target_bits"]] + row["words"][32:]
            rows.append(dict(address=row["address"], words=words))
        request = d["request"] | dict(contexts=rows, refine=True, details=False, warmup=1, repeats=1)
        cases.append(dict(id=name, group=d["evidence"]["group"], count=len(request["candidates"]),
                          truth=d["ranked"]["rows"][d["reference"]]["address"],
                          request=json.dumps(request), before_ms=[], after_ms=[],
                          baseline_correct=None, candidate_correct=None, context_candidates=None))
    for pair in range(pairs):
        for case in cases:
            sequence = ((baseline, "before_ms"), (candidate, "after_ms"))
            if pair % 2:
                sequence = tuple(reversed(sequence))
            for driver, key in sequence:
                process = subprocess.run([str(driver)], input=case["request"],
                                         capture_output=True, text=True, check=True, timeout=120)
                result = json.loads(process.stdout)
                case[key].append(result["rank_ms"][0])
                correct = result["leaders"] == [case["truth"]]
                field = "baseline_correct" if key == "before_ms" else "candidate_correct"
                if case[field] is not None and case[field] != correct:
                    raise AssertionError("nondeterministic native prediction")
                case[field] = correct
                if key == "after_ms":
                    case["context_candidates"] = result["context_candidates"]
        print(f"completed pair {pair + 1}/{pairs}", flush=True)
    for case in cases:
        del case["truth"], case["request"]
        case["before_median_ms"] = median(case["before_ms"])
        case["after_median_ms"] = median(case["after_ms"])
        case["ratio"] = case["after_median_ms"] / case["before_median_ms"]
    result = dict(schema="id1-native-paired-ranking/v1", pairs=pairs,
                  baseline_sha256=sha256(baseline), candidate_sha256=sha256(candidate),
                  boundary="native rank plus context refinement; excludes live reads and JSON IO",
                  before_sum_medians_ms=sum(c["before_median_ms"] for c in cases),
                  after_sum_medians_ms=sum(c["after_median_ms"] for c in cases), cases=cases)
    result["ratio"] = result["after_sum_medians_ms"] / result["before_sum_medians_ms"]
    Path(output).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("aggregate ratio", result["ratio"], "correct", sum(c["candidate_correct"] for c in cases), len(cases), flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("data", "baseline", "candidate", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--pairs", type=int, default=7)
    args = parser.parse_args()
    benchmark(args.data, args.baseline, args.candidate, args.output, args.pairs)
