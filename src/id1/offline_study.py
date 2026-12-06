"""Offline ID1 research on operator-labeled CER pools; never accesses a process.

The CER SDK verifies snapshots. Labels admit/evaluate captures, and never enter
the native scoring request. Raw candidate caches are local research artifacts.
SPDX-License-Identifier: GPL-3.0-only
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import subprocess

OFFSETS = (-32, -16, -8, 48, 64, 72, 80)
ROOT = Path(__file__).resolve().parents[2]


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def sdk_dataset(path):
    spec = importlib.util.spec_from_file_location("cer_snapshot", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.Dataset


def admit(folder):
    """Check both declared membership and actual binary membership before use."""
    folder = Path(folder)
    if not (folder / "annotation.json").is_file():
        return None, "missing_annotation"
    annotation = read_json(folder / "annotation.json")
    if annotation.get("status") != "labeled":
        return None, "not_labeled"
    if annotation.get("in_initial_pool") is not True:
        return None, "truth_not_declared_in_pool"
    if annotation.get("label") != "positive" or annotation.get("source") != "operator":
        raise ValueError("unsupported truth provenance")
    address = int(annotation["ground_truth_address"], 0)
    data = (folder / "initial-pool.bin").read_bytes()
    pool = [v[0] for v in struct.iter_unpack("<Q", data)]
    if address not in pool:
        return None, "truth_absent_from_binary_pool"
    if pool != sorted(set(pool)):
        raise ValueError("pool must have sorted unique addresses")
    return (annotation, pool), None


class Words:
    """Index already verified blocks, retaining validity and cross-block reads."""
    def __init__(self, blocks):
        self.blocks = [(int(b["base"], 16), data, valid) for b, data, valid in blocks]
        self.starts = [b[0] for b in self.blocks]

    def word(self, address):
        if address < 0:
            return None
        output = bytearray()
        while len(output) < 4:
            index = bisect_right(self.starts, address) - 1
            if index < 0:
                return None
            start, data, valid = self.blocks[index]
            offset = address - start
            if offset >= len(data):
                return None
            size = min(4 - len(output), len(data) - offset)
            if not all(valid[offset:offset + size]):
                return None
            output.extend(data[offset:offset + size])
            address += size
        return struct.unpack("<I", output)[0]


def candidates_from_snapshot(pool, dataset, meta, target_bits):
    """Replay ID1's aligned writable exact-value population on a single frame.

    Repeated live reads cannot be reconstructed from one observation. A changed
    value stays changed; it is never replaced with its discovery value.
    """
    words = Words(dataset.iter_blocks(0))
    regions = meta["regions"]
    starts = [int(r["base"], 16) for r in regions]
    candidates, excluded = [], dict(range_or_alignment=0, unknown_region=0, not_writable=0,
                                     missing_value=0, changed_value=0)
    for address in pool:
        if not 0x10000 <= address <= 0x7FFFFFFFFFFF or address % 4:
            excluded["range_or_alignment"] += 1
            continue
        index = bisect_right(starts, address) - 1
        if index < 0 or address + 4 > starts[index] + regions[index]["size"]:
            excluded["unknown_region"] += 1
            continue
        if not regions[index]["readable"] or not regions[index]["writable"]:
            excluded["not_writable"] += 1
            continue
        value = words.word(address)
        if value is None:
            excluded["missing_value"] += 1
            continue
        if value != target_bits:
            excluded["changed_value"] += 1
            continue
        candidates.append(dict(address=address, value=value,
                               words=[words.word(address + offset) for offset in OFFSETS]))
    return candidates, excluded


def prepare(reports, sdk, driver, output):
    Dataset = sdk_dataset(sdk)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    summary = dict(schema="id1-offline-pools/v1", sdk_sha256=sha256(sdk),
                   driver_sha256=sha256(driver), datasets=[], excluded=[])
    groups = {}
    for folder in sorted(Path(reports).glob("20??-??-??/cer-pool-*")):
        if not (folder / "capture.json").is_file():
            continue
        admitted, reason = admit(folder)
        if reason:
            summary["excluded"].append(dict(dataset=folder.name, reason=reason))
            continue
        annotation, pool = admitted
        name = f"P{len(summary['datasets']) + 1:02}"
        paths = [p for p in folder.rglob("*") if p.is_file() and p.name != ".writer.lock"]
        before = {str(p.relative_to(folder)): [sha256(p), p.stat().st_mtime_ns] for p in paths}
        capture = read_json(folder / "capture.json")
        assert capture["pool_file"] == "initial-pool.bin" and capture["snapshot"] == "windows.cersnap"
        if "initial_pool_sha256" in capture:
            assert sha256(folder / "initial-pool.bin") == capture["initial_pool_sha256"]
        dataset = Dataset(folder / "windows.cersnap")
        assert dataset.verify() == {"verified": True, "frames": 1}
        meta = dataset.frame(0)
        assert dataset.manifest["version"] in (1, 2, 3)
        assert annotation["frame"] == 0 and annotation["value_type"] == "f32"
        identity = dataset.manifest["identity"]
        key = (identity["pid"], identity["creation_time"])
        group = groups.setdefault(key, f"G{len(groups) + 1:02}")
        scan = meta["scan"]
        assert (scan["pid"], scan["creation_time"]) == key
        assert scan["value_type"] == "f32" and scan["query"]["mode"] == "exact"
        target_bits = struct.unpack("<I", struct.pack("<f", float(scan["query"]["value"])))[0]
        selection = list(struct.iter_unpack("<6Q", (dataset.directory(0) / "selection.bin").read_bytes()))
        assert [r[0] for r in selection] == pool
        assert all(r[1:3] == (8, 4) for r in selection)
        assert len(pool) == capture["initial_candidates"] == capture["captured_candidates"] == meta["stats"]["records"]
        candidates, excluded = candidates_from_snapshot(pool, dataset, meta, target_bits)
        request = dict(candidates=candidates, target_bits=target_bits)
        if excluded["unknown_region"]:
            # Do not fabricate eligibility when the capture lacks region metadata.
            ranked = dict(rows=[], leaders=[])
            replay_status = "UNCOMPUTABLE_REGION_METADATA"
        else:
            completed = subprocess.run([str(driver)], input=json.dumps(request), text=True,
                                       capture_output=True, timeout=120, check=True)
            ranked = json.loads(completed.stdout)
            replay_status = "COMPUTED"
        truth = int(annotation["ground_truth_address"], 0)
        index = next((i for i, row in enumerate(ranked["rows"]) if row["address"] == truth), None)
        if index is not None:
            words = Words(dataset.iter_blocks(0))
            maximum = ranked["rows"][0]["model"]
            band = [r for r in ranked["rows"] if maximum - r["model"] <= 2.0 + 1e-10]
            context = [dict(address=r["address"], model=r["model"],
                            words=[words.word(r["address"] + offset)
                                   for offset in range(-128, 129, 4) if offset]) for r in band]
            context_data = dict(id=name, group=group,
                                reference=next((i for i, r in enumerate(context) if r["address"] == truth), None),
                                rows=context)
            (output / f"{name}-context.json").write_text(json.dumps(context_data) + "\n", encoding="utf-8")
        evidence = dict(id=name, dataset=folder.name, day=folder.parent.name, group=group,
                        initial_count=len(pool), scored_count=len(candidates), exclusions=excluded,
                        discovery_complete=capture.get("discovery_complete"),
                        capture_complete=capture.get("capture_complete", meta["stats"].get("capture_complete")),
                        replay_status=replay_status,
                        truth_survives_filter=index is not None if replay_status == "COMPUTED" else None,
                        baseline_unique_top1=ranked["leaders"] == [truth] if replay_status == "COMPUTED" else None,
                        baseline_rank=None if index is None else index + 1,
                        baseline_leader_count=len(ranked["leaders"]),
                        initial_pool_sha256=sha256(folder / "initial-pool.bin"),
                        snapshot_sha256=sha256(folder / "windows.cersnap/manifest.json"),
                        input_fingerprints=before)
        with gzip.open(output / f"{name}.json.gz", "wt", encoding="utf-8") as stream:
            json.dump(dict(request=request, ranked=ranked, reference=index, evidence=evidence), stream)
        after = {str(p.relative_to(folder)): [sha256(p), p.stat().st_mtime_ns] for p in paths}
        assert before == after, "input changed during evaluation"
        summary["datasets"].append(evidence)
        print(name, group, len(candidates), evidence["baseline_rank"], evidence["baseline_unique_top1"], flush=True)
    summary["groups"] = len(groups)
    (output / "inventory.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", required=True, type=Path)
    parser.add_argument("--sdk", required=True, type=Path)
    parser.add_argument("--driver", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    prepare(args.reports, args.sdk, args.driver, args.output)
