"""Offline, full-pool u32=3 statistics. Python 3.11+ and the CER Python SDK.

No target-process APIs, ranking, training, or dataset mutation.
SPDX-License-Identifier: GPL-3.0-only
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter
from contextlib import ExitStack
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import struct

MAX_ADDRESS = (1 << 64) - 1
FLAGS = ("discovery_complete", "capture_complete", "region_metadata_complete")
RAW_FIELDS = {"state": 1, "protect": 2, "type": 4, "allocation_base": 8, "allocation_protect": 16}


def read_json(path):
    path = Path(path)
    if path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError(f"metadata too large: {path.name}")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    with Path(path).open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_sdk(path):
    path = Path(path).resolve(strict=True)
    spec = importlib.util.spec_from_file_location("module2_cer_snapshot_sdk", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class WindowReader:
    """Index verified block descriptors; read at most 64 KiB per payload chunk.

    Seeking directly into saved payloads avoids rescanning blocks for overlapping
    windows. Neither the pool nor all payload bytes are loaded into memory.
    """
    def __init__(self, dataset, stack):
        root = dataset.directory(0)
        self.blocks = []
        with (root / "blocks.jsonl").open("rb") as file:
            for line in file:
                block = json.loads(line)
                self.blocks.append((int(block["base"], 16), block["length"], block["data_offset"], block["valid_offset"]))
        self.bases = [row[0] for row in self.blocks]
        self.data = stack.enter_context((root / "data.bin").open("rb"))
        self.valid = stack.enter_context((root / "valid.bin").open("rb"))

    def chunks(self, address, length):
        index = max(0, bisect_right(self.bases, address) - 1)
        while length:
            require(index < len(self.blocks), "window outside captured blocks")
            base, size, data_offset, valid_offset = self.blocks[index]
            if address >= base + size:
                index += 1
                continue
            require(address >= base, "window crosses an uncaptured gap")
            offset = address - base
            take = min(length, size - offset, 65536)
            self.data.seek(data_offset + offset)
            payload = self.data.read(take)
            self.valid.seek(valid_offset + offset // 8)
            mask = self.valid.read(((offset % 8) + take + 7) // 8)
            require(len(payload) == take and len(mask) == ((offset % 8) + take + 7) // 8, "truncated payload")
            flags = bytes((mask[(offset % 8 + i) // 8] >> ((offset + i) % 8)) & 1 for i in range(take))
            yield payload, flags
            address += take
            length -= take

    def scalar(self, address):
        data, valid = bytearray(), bytearray()
        for payload, flags in self.chunks(address, 4):
            data.extend(payload)
            valid.extend(flags)
        return bytes(data), bytes(valid)

    def words(self, address, before, after, byte_counts=None):
        skip = before % 4
        offset = -before + skip
        carry = carry_valid = b""
        for payload, flags in self.chunks(address - before, before + 4 + after):
            if byte_counts is not None:
                byte_counts["requested"] += len(payload)
                byte_counts["valid"] += sum(flags)
            consume = min(skip, len(payload))
            skip -= consume
            payload, flags = carry + payload[consume:], carry_valid + flags[consume:]
            complete = len(payload) // 4 * 4
            for index in range(0, complete, 4):
                if offset != 0:
                    yield offset, payload[index:index + 4], flags[index:index + 4]
                offset += 4
            carry, carry_valid = payload[complete:], flags[complete:]


def empty_word_stats():
    return dict(observations=0, valid=0, invalid=0, zero=0, integer_3=0,
                u32_min=None, u32_max=None, i32_min=None, i32_max=None,
                f32_finite=0, f32_nonfinite=0, f32_min=None, f32_max=None)


def extrema(stats, prefix, value):
    for suffix, compare in (("min", min), ("max", max)):
        key = prefix + "_" + suffix
        stats[key] = value if stats[key] is None else compare(stats[key], value)


def add_word(stats, data, valid):
    stats["observations"] += 1
    if not all(valid):
        stats["invalid"] += 1
        return
    stats["valid"] += 1
    unsigned, signed, floating = struct.unpack("<I", data)[0], struct.unpack("<i", data)[0], struct.unpack("<f", data)[0]
    stats["zero"] += unsigned == 0
    stats["integer_3"] += unsigned == 3
    extrema(stats, "u32", unsigned)
    extrema(stats, "i32", signed)
    if math.isfinite(floating):
        stats["f32_finite"] += 1
        extrema(stats, "f32", floating)
    else:
        stats["f32_nonfinite"] += 1


def validate_case(case, sdk):
    capture, request, scan = (read_json(case / name) for name in ("capture.json", "request.json", "scan.json"))
    require(capture["schema"] == "cer-initial-pool/v3" and capture["status"] == "CAPTURED" and capture.get("module") == "module2", "not a validated module2 capture")
    require(request["schema"] == "cer-module2-pool-request/v1" and request["module"] == "module2" and
            request["value_type"] == "u32" and type(request["value"]) is int and request["value"] == 3, "unexpected module2 request")
    require(capture["provenance"]["request_sha256"] == digest(case / "request.json") and
            capture["provenance"]["run_id"] == request["run_id"], "request provenance mismatch")
    query = capture["scan_request"]
    require(query["value_type"] == "u32" and query["value"] == "3" and query["mode"] == "exact" and
            query["epsilon"] == 0 and capture["value_width"] == 4, "expected exact four-byte integer 3")
    for field in ("before", "after", "alignment"):
        require(type(query[field]) is int and query[field] == request[field], f"request {field} mismatch")
    require(query["before"] >= 0 and query["after"] >= 0 and query["before"] + query["after"] + 4 <= MAX_ADDRESS, "invalid window size")
    require(0 < query["alignment"] <= 0xffffffff and
            0 <= int(query["start"], 16) < int(query["end"], 16) <= MAX_ADDRESS, "invalid scan bounds/alignment")
    require(all(int(query[key], 16) == int(request[key], 16) for key in ("start", "end")), "scan range mismatch")
    dataset = sdk.Dataset(case / "windows.cersnap")
    dataset.verify()
    manifest, frame = dataset.manifest, dataset.frame(0)
    require(manifest["version"] == 3 and len(manifest["frames"]) == 1 and
            manifest["request"]["mode"] == "candidate-windows" and manifest["request"]["sampling"] == "fixed" and
            manifest["request"]["source"]["kind"] == "current-scan", "unexpected snapshot contract")
    require(all(manifest["request"][key] == query[key] for key in ("before", "after")), "snapshot window mismatch")
    metadata = scan["native"]["metadata"]
    require(frame["scan"] == metadata and metadata["value_type"] == "u32" and metadata["width"] == 4 and
            metadata["query"]["mode"] == "exact" and metadata["query"]["value"] == "3" and metadata["query"]["epsilon"] == 0,
            "scan provenance/type mismatch")
    require(all(manifest["identity"][key] == metadata[key] for key in ("pid", "creation_time", "pointer_width")) and
            metadata["pid"] == request["target_pid"] and metadata["creation_time"] == int(request["target_creation_time"]), "target identity mismatch")
    for field in ("alignment", "start", "end"):
        require(metadata["options"][field] == query[field], f"native scan {field} mismatch")
    require(all(metadata["options"].get(field) is None for field in ("writable", "executable", "kind", "module")), "unexpected discovery filter")
    count = capture["initial_candidates"]
    require(type(count) is int and count >= 0 and count == capture["captured_candidates"] == scan["initial_candidates"] ==
            scan["native"]["stats"]["matches"] == frame["stats"]["records"], "candidate counts disagree")
    require(scan["status_code"] in (0, 6) and scan["discovery_complete"] ==
            (scan["status_code"] == 0 and scan["native"]["stats"]["complete"]), "scan completeness mismatch")
    expected_flags = {key: frame["stats"][key] for key in FLAGS}
    expected_flags["discovery_complete"] &= scan["discovery_complete"]
    require(all(type(capture[key]) is bool and capture[key] == expected_flags[key] for key in FLAGS) and
            capture["complete"] == all(expected_flags.values()) and
            capture["eligible_for_complete_pool_evaluation"] == expected_flags["discovery_complete"], "capture completeness mismatch")
    root = dataset.directory(0)
    for path, width in ((case / "initial-pool.bin", 8), (root / "selection.bin", 48), (root / "discovery.bin", 12)):
        require(path.stat().st_size == count * width, f"unexpected file length: {path.name}")
    require(digest(case / "initial-pool.bin") == capture["initial_pool_sha256"], "initial pool checksum mismatch")
    require(digest(case / "value-observations.jsonl") == capture["value_observations"]["sha256"], "value observations checksum mismatch")
    return capture, dataset, frame


def iter_records(case, dataset, capture, reader, stack):
    pool = stack.enter_context((case / "initial-pool.bin").open("rb"))
    selection = stack.enter_context((dataset.directory(0) / "selection.bin").open("rb"))
    discovery = stack.enter_context((dataset.directory(0) / "discovery.bin").open("rb"))
    observations = stack.enter_context((case / "value-observations.jsonl").open("rb"))
    query, previous = capture["scan_request"], -1
    for _ in range(capture["initial_candidates"]):
        address = struct.unpack("<Q", pool.read(8))[0]
        row = struct.unpack("<6Q", selection.read(48))
        original_address, original = struct.unpack("<Q4s", discovery.read(12))
        require(address > previous and address == original_address and address % query["alignment"] == 0 and
                int(query["start"], 16) <= address and address + 4 <= int(query["end"], 16), "pool address/order mismatch")
        require(row == (address, 4, 4, MAX_ADDRESS, address - query["before"], query["before"] + 4 + query["after"]), "pool selection mismatch")
        require(original == b"\x03\0\0\0", "discovery value is not u32=3")
        previous = address
        sampled, valid = reader.scalar(address)
        change = "unknown" if not all(valid) else "unchanged" if sampled == original else "changed"
        observed = json.loads(observations.readline(16 * 1024 * 1024 + 1))
        require(observed["address"] == f"0x{address:016X}" and observed["value_type"] == "u32" and
                observed["discovery"]["bytes"] == original.hex() and observed["captured"]["bytes"] == sampled.hex() and
                observed["captured"]["valid"] == valid.hex() and observed["change_status"] == change, "persisted value observation mismatch")
        yield address, sampled, valid, change
    require(not observations.read(1), "extra value observations")


def in_pool(path, address):
    with path.open("rb") as file:
        low, high = 0, path.stat().st_size // 8
        while low < high:
            middle = (low + high) // 2
            file.seek(middle * 8)
            value = struct.unpack("<Q", file.read(8))[0]
            if value == address:
                return True
            if value < address:
                low = middle + 1
            else:
                high = middle
    return False


def annotation_report(case, capture, reader):
    """Called only after every population statistic has been accumulated."""
    path = case / "annotation.json"
    if not path.is_file():
        return {"status": "missing"}
    try:
        annotation = read_json(path)
        require(annotation["schema"] == "cer-ground-truth/v2" and annotation["value_type"] == "u32" and
                annotation["frame"] == 0 and annotation["snapshot"] == "windows.cersnap", "annotation type/frame mismatch")
        if annotation["status"] != "labeled":
            require(annotation["status"] in ("pending", "unlabeled"), "unknown annotation status")
            return annotation
        address = int(annotation["ground_truth_address"], 16)
        require(0 < address < MAX_ADDRESS and annotation["label"] == "positive", "invalid truth address/label")
        present = in_pool(case / "initial-pool.bin", address)
        require(annotation["in_initial_pool"] is present and annotation["recall_status"] == ("in_pool" if present else "not_in_pool") and
                annotation["candidate_key"] == (f"address:{address:016X}:04" if present else None), "annotation pool membership mismatch")
        if present:
            query = capture["scan_request"]
            context = {}
            for offset, data, flags in reader.words(address, query["before"], query["after"]):
                values = {"bytes": data.hex(), "valid": flags.hex(), "u32": None, "i32": None, "f32": None}
                if all(flags):
                    values["u32"], values["i32"] = struct.unpack("<I", data)[0], struct.unpack("<i", data)[0]
                    floating = struct.unpack("<f", data)[0]
                    values["f32"] = floating if math.isfinite(floating) else str(floating)
                context[str(offset)] = values
            annotation = dict(annotation, neighborhood=context)
        return annotation
    except (ValueError, KeyError, TypeError) as error:
        return {"status": "invalid", "error": str(error)}


def analyze_case(directory, sdk):
    case = Path(directory).resolve(strict=True)
    capture, dataset, frame = validate_case(case, sdk)
    summary = dict(case=str(case), candidates=capture["initial_candidates"],
                   completeness={key: capture[key] for key in (*FLAGS, "complete", "eligible_for_complete_pool_evaluation")},
                   value_changes={key: 0 for key in ("changed", "unchanged", "unknown")},
                   scalar_bytes={"requested": 0, "valid": 0}, window_bytes={"requested": 0, "valid": 0},
                   alignment={str(n): Counter() for n in (4, 8, 16)},
                   regions={key: Counter() for key in ("kind", "writable", *RAW_FIELDS)}, neighborhood={})
    regions, bases = frame["regions"], [int(r["base"], 16) for r in frame["regions"]]
    query = capture["scan_request"]
    with ExitStack() as stack:
        reader = WindowReader(dataset, stack)
        for address, sampled, valid, change in iter_records(case, dataset, capture, reader, stack):
            summary["value_changes"][change] += 1
            summary["scalar_bytes"]["requested"] += 4
            summary["scalar_bytes"]["valid"] += sum(valid)
            for modulus, counts in summary["alignment"].items():
                counts[str(address % int(modulus))] += 1
            index = bisect_right(bases, address) - 1
            region = regions[index] if index >= 0 and address < bases[index] + regions[index]["size"] else None
            for field, counts in summary["regions"].items():
                value = "unknown"
                if region is not None:
                    if field in RAW_FIELDS:
                        if region["win32"]["valid_fields"] & RAW_FIELDS[field]:
                            value = str(region["win32"][field])
                    elif field == "writable":
                        value = str(region[field]).lower()
                    else:
                        value = str(region[field])
                counts[value] += 1
            for offset, data, flags in reader.words(address, query["before"], query["after"], summary["window_bytes"]):
                stats = summary["neighborhood"].setdefault(str(offset), empty_word_stats())
                add_word(stats, data, flags)
        require(all(summary["value_changes"][key] == capture["value_observations"][key] for key in summary["value_changes"]), "value change counts mismatch")
        for field in ("scalar_bytes", "window_bytes"):
            summary[field]["invalid"] = summary[field]["requested"] - summary[field]["valid"]
        summary["annotation"] = annotation_report(case, capture, reader)
    operation_path = case / "operation.json"
    summary["operation"] = read_json(operation_path) if operation_path.is_file() else {"status": "missing"}
    return summary


def aggregate(cases):
    totals = dict(cases=len(cases), candidates=sum(case["candidates"] for case in cases),
                  complete_cases=sum(case["completeness"]["complete"] for case in cases),
                  complete_discovery_cases=sum(case["completeness"]["discovery_complete"] for case in cases),
                  annotation_status=dict(Counter(case["annotation"]["status"] for case in cases)),
                  value_changes=Counter(), scalar_bytes=Counter(), window_bytes=Counter(),
                  alignment={str(n): Counter() for n in (4, 8, 16)},
                  regions={key: Counter() for key in ("kind", "writable", *RAW_FIELDS)}, neighborhood={})
    for case in cases:
        for key in ("value_changes", "scalar_bytes", "window_bytes"):
            totals[key].update(case[key])
        for key in ("alignment", "regions"):
            for name, counts in case[key].items():
                totals[key][name].update(counts)
        for offset, stats in case["neighborhood"].items():
            combined = totals["neighborhood"].setdefault(offset, empty_word_stats())
            for key, value in stats.items():
                if key.endswith(("_min", "_max")):
                    if value is not None:
                        op = min if key.endswith("_min") else max
                        combined[key] = value if combined[key] is None else op(combined[key], value)
                else:
                    combined[key] += value
    return totals


def markdown(report):
    lines = ["# Module2 initial-pool analysis", "", "Exact u32=3; all discovered candidates retained.", "",
             "Window byte counts are candidate-weighted: overlapping windows count once per candidate. "
             "Neighborhood offsets are multiples of four relative to each candidate; offset zero is excluded. "
             "Invalid bytes never enter numeric statistics. Other candidates are unlabeled, not negative examples.", ""]
    for title, summary in [("Aggregate", report["aggregate"])] + [(case["case"], case) for case in report["cases"]]:
        lines.extend([f"## {title}", "", f"Candidates: **{summary['candidates']}**", ""])
        for field in ("completeness", "value_changes", "scalar_bytes", "window_bytes", "alignment", "regions"):
            if field in summary:
                lines.extend([f"### {field}", "", "```json", json.dumps(summary[field], indent=2, sort_keys=True, allow_nan=False), "```", ""])
        lines.extend(["### Neighborhood", "", "| Offset | Valid / observed | Zero | Integer 3 | u32 range | i32 range | Finite f32 range | Nonfinite f32 |",
                      "| --- | --- | --- | --- | --- | --- | --- | --- |"])
        for offset, stats in sorted(summary["neighborhood"].items(), key=lambda pair: int(pair[0])):
            def span(prefix):
                return "unavailable" if stats[prefix + "_min"] is None else f"{stats[prefix + '_min']} .. {stats[prefix + '_max']}"
            lines.append(f"| {offset} | {stats['valid']} / {stats['observations']} | {stats['zero']} | {stats['integer_3']} | {span('u32')} | {span('i32')} | {span('f32')} | {stats['f32_nonfinite']} |")
        lines.append("")
        if "annotation" in summary:
            lines.extend(["### Annotation (joined after statistics)", "", "```json", json.dumps(summary["annotation"], indent=2, sort_keys=True, allow_nan=False), "```", ""])
            lines.extend(["Operation status: " + summary["operation"]["status"], ""])
        else:
            lines.extend([f"Complete cases: {summary['complete_cases']} / {summary['cases']}", "",
                          "Annotation status: " + json.dumps(summary["annotation_status"], sort_keys=True), ""])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", action="append", required=True, type=Path, help="explicit module2 dataset; repeat for multiple cases")
    parser.add_argument("--out", required=True, type=Path, help="new analysis directory outside every dataset")
    parser.add_argument("--sdk-path", type=Path, help="CER sdk/python/cer_snapshot.py; defaults to the first case's recorded CER installation")
    args = parser.parse_args(argv)
    try:
        cases = [path.resolve(strict=True) for path in args.case]
        require(len(set(cases)) == len(cases), "duplicate case directories")
        output = args.out.resolve()
        require(not output.exists() and all(not output.is_relative_to(case) for case in cases), "choose a new output directory outside every dataset")
        sdk_path = args.sdk_path or Path(read_json(cases[0] / "request.json")["cer_path"]).parent / "sdk/python/cer_snapshot.py"
        sdk = load_sdk(sdk_path)
        summaries = [analyze_case(case, sdk) for case in cases]
        report = {"schema": "cer-module2-pool-analysis/v1", "cases": summaries, "aggregate": aggregate(summaries)}
        encoded = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
        rendered = markdown(report)
        output.mkdir(parents=True, exist_ok=False)
        (output / "summary.json").write_text(encoded, encoding="utf-8")
        (output / "summary.md").write_text(rendered, encoding="utf-8")
        print(f"Analyzed {len(cases)} cases, {report['aggregate']['candidates']} candidates. Reports: {output}")
        return 0
    except (OSError, ValueError, KeyError, TypeError, struct.error) as error:
        parser.exit(1, f"Analysis failed: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
