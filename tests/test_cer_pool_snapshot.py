"""Opt-in native integration: CER_POOL_NATIVE_TESTS=1, with CER_EXE optional.

Build the DLL first and set CER_POOL_DLL to its absolute path. Every capture
scenario runs the C++ source, native DLL command and DLL compatibility entry.
Uses an owned disposable process, never an existing application. Keep --basetemp
under reports/YYYY-MM-DD/cer-pool-tests-*.
"""
import ctypes
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import shutil
import zipfile

import pytest


ROOT = Path(__file__).resolve().parents[1]
CER = Path(os.environ.get("CER_EXE", r"D:\Projects\cheat-engine-in-rust\target\dist\cer\cer.exe"))
pytestmark = pytest.mark.skipif(
    sys.platform != "win32" or os.environ.get("CER_POOL_NATIVE_TESTS") != "1",
    reason="Opt-in Windows CER/MSVC integration tests",
)


@pytest.fixture(scope="module")
def target():
    process = subprocess.Popen(
        [sys.executable, str(ROOT / "tests/fixtures/cer_pool_target.py")],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW,
    )
    try:
        info = json.loads(process.stdout.readline())
        yield info
    finally:
        process.communicate("exit\n", timeout=15)
        assert process.returncode == 0


@pytest.fixture(scope="module", params=["source", "dll", "compat"])
def entry(request):
    if request.param == "source":
        return ["cpp", str(ROOT / "src/cer_pool_snapshot.cpp"), "--profile", "release"], os.environ.copy()
    dll_text = os.environ.get("CER_POOL_DLL")
    assert dll_text, "Build the DLL and set CER_POOL_DLL before running native integration tests"
    dll = Path(dll_text).resolve()
    assert dll.is_file(), f"Missing capture DLL: {dll}"
    environment = os.environ.copy()
    if request.param == "dll":
        return ["dll", "run", str(dll)], environment
    environment["CER_POOL_SNAPSHOT_DLL"] = str(dll)
    return ["cpp", str(ROOT / "src/cer_pool_snapshot_loader.cpp"), "--profile", "release"], environment


@pytest.fixture(scope="module")
def cache(tmp_path_factory):
    assert CER.is_file(), f"Missing CER executable: {CER}"
    return tmp_path_factory.mktemp("cache")


def capture(target, cache, output, *, entry, before=16, after=32, alignment=1,
            start=None, end=None, answers=None, mode="inproc"):
    if answers is None:
        answers = [hex(target["truth"])]
    scan_start = target["start"] if start is None else start
    scan_end = target["end"] if end is None else end
    entries = [str(before), str(after), str(alignment),
               hex(scan_start) if isinstance(scan_start, int) else scan_start,
               hex(scan_end) if isinstance(scan_end, int) else scan_end, str(output), *answers]
    command = [str(CER), "--pid", str(target["pid"]), *entry[0],
               "--mode", mode, "--timeout-ms", "180000"]
    if entry[0][0] == "cpp":
        command.extend(["--cache", str(cache)])
    return subprocess.run(
        command,
        input="\n".join(entries) + "\n", capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=200, cwd=ROOT,
        creationflags=subprocess.CREATE_NO_WINDOW, env=entry[1],
    )


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_dataset(directory):
    # Use CER's independent, checksumming Python reader to verify the dataset.
    sdk = CER.parent / "sdk/python/cer_snapshot.py"
    if not sdk.is_file():
        sdk = CER.parents[2] / "sdk/python/cer_snapshot.py"
    assert sdk.is_file(), f"Missing CER Python snapshot reader: {sdk}"
    spec = importlib.util.spec_from_file_location("pool_test_cer_snapshot", sdk)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    dataset = module.Dataset(directory)
    dataset.verify()
    return dataset


def native_region(target, address):
    """Independent read-only Win32 oracle; production collection uses CER only."""
    class MemoryBasicInformation(ctypes.Structure):
        _fields_ = [("BaseAddress", ctypes.c_void_p), ("AllocationBase", ctypes.c_void_p),
                    ("AllocationProtect", ctypes.c_uint32), ("PartitionId", ctypes.c_uint16),
                    ("RegionSize", ctypes.c_size_t), ("State", ctypes.c_uint32),
                    ("Protect", ctypes.c_uint32), ("Type", ctypes.c_uint32)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.VirtualQueryEx.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                      ctypes.POINTER(MemoryBasicInformation), ctypes.c_size_t]
    kernel.VirtualQueryEx.restype = ctypes.c_size_t
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel.CloseHandle.restype = ctypes.c_int
    handle = kernel.OpenProcess(0x0400, False, target["pid"])
    assert handle, ctypes.get_last_error()
    try:
        info = MemoryBasicInformation()
        assert kernel.VirtualQueryEx(handle, address, ctypes.byref(info), ctypes.sizeof(info)) == ctypes.sizeof(info)
        return {name: getattr(info, name) for name, _ in info._fields_}
    finally:
        assert kernel.CloseHandle(handle)


def assert_region_matches_native(region, target):
    expected = native_region(target, int(region["base"], 16))
    assert int(region["base"], 16) == expected["BaseAddress"]
    assert region["size"] == expected["RegionSize"]
    raw = region["win32"]
    fields = [("state", "State", 1), ("protect", "Protect", 2), ("type", "Type", 4),
              ("allocation_base", "AllocationBase", 8), ("allocation_protect", "AllocationProtect", 16)]
    for name, native_name, bit in fields:
        assert name in raw
        if raw["valid_fields"] & bit:
            actual = int(raw[name], 16) if name == "allocation_base" else raw[name]
            assert actual == expected[native_name], (name, actual, expected[native_name])
    return raw


def test_entire_unaligned_pool_and_separate_positive_label(target, cache, tmp_path, entry):
    output = tmp_path / "full pool 中文 & spaces"
    result = capture(target, cache, output, entry=entry)
    assert result.returncode == 0, result.stdout + result.stderr
    summary = read_json(output / "capture.json")
    assert summary["status"] == "CAPTURED"
    assert summary["complete"] is True
    assert summary["initial_candidates"] == summary["captured_candidates"] == 9001
    assert summary["scan_request"]["value_type"] == "f32"
    assert summary["scan_request"]["value"] == "100"
    assert summary["schema"] == "cer-initial-pool/v3"
    assert summary["discovery_complete"] is summary["capture_complete"] is summary["region_metadata_complete"] is True
    assert summary["eligible_for_complete_pool_evaluation"] is True
    assert read_json(output / "operation.json")["status"] == "COMPLETED"
    assert summary["validation"] == {"snapshot_verified": True, "pool_selection_consistent": True, "process_identity_matched": True}
    assert summary["value_observations"]["unchanged"] == 9001
    assert summary["value_observations"]["changed"] == summary["value_observations"]["unknown"] == 0
    assert summary["value_observations"]["sha256"] == hashlib.sha256((output / "value-observations.jsonl").read_bytes()).hexdigest()
    assert summary["required_snapshot_version"] == 3
    assert summary["region_metadata"]["bounds"] == "[base,base+size)"
    assert read_json(output / "region-capability.json")["complete"] is True
    rows = [row[0] for row in struct.iter_unpack("<Q", (output / "initial-pool.bin").read_bytes())]
    assert rows == [target["first"] + i * 8 for i in range(9001)]
    dataset = load_dataset(output / "windows.cersnap")
    samples = list(dataset.iter_samples(0))
    assert [int(sample["address"], 16) for sample in samples] == rows
    assert all(sample["window_length"] == 16 + 4 + 32 for sample in samples)
    frame = dataset.frame(0)
    frame_dir = output / "windows.cersnap" / read_json(output / "windows.cersnap/manifest.json")["frames"][0]["directory"]
    discovery = list(struct.iter_unpack("<Qf", (frame_dir / "discovery.bin").read_bytes()))
    assert discovery == [(address, 100.0) for address in rows]
    assert frame["stats"]["discovery_complete"] is True
    assert frame["version"] == 3
    assert frame["stats"]["region_metadata_complete"] is True
    assert frame["region_query"]["errors"] == []
    assert frame["started_us"] <= frame["region_query"]["started_us"] <= frame["region_query"]["finished_us"] <= frame["finished_us"]
    assert len(frame["regions"]) == 1
    region = frame["regions"][0]
    raw = assert_region_matches_native(region, target)
    assert int(region["base"], 16) == target["base"]
    assert region["size"] == target["span"]  # Original region, not clipped to a window.
    assert raw["valid_fields"] == 31
    assert raw["state"] == 0x1000 and raw["protect"] == 0x04 and raw["type"] == 0x20000
    assert int(raw["allocation_base"], 16) == target["allocation"] != target["base"]
    assert raw["allocation_protect"] == 0x01 != raw["protect"]
    for sample in samples:
        metadata = dataset.window_regions(0, int(sample["window_start"], 16), sample["window_length"])
        assert metadata["region_metadata_complete"] is True
        assert metadata["regions"] == [region]
        assert metadata["region_query_errors"] == []
    annotation = read_json(output / "annotation.json")
    assert annotation["status"] == "labeled"
    assert annotation["ground_truth_address"] == f"0x{target['truth']:016X}"
    assert annotation["in_initial_pool"] is True
    assert annotation["other_candidates"] == "unlabeled"
    assert annotation["candidate_key"] in {sample["key"] for sample in samples}
    assert b"ground_truth" not in (output / "windows.cersnap/manifest.json").read_bytes()
    assert result.stdout.index("Capture finished.") < result.stdout.index("Known ground-truth address")
    # The two readers independently check hashes, counts, ordering and validity.
    verified = subprocess.run([str(CER), "snapshot", "verify", str(output / "windows.cersnap")],
                              capture_output=True, text=True, timeout=30)
    assert verified.returncode == 0, verified.stdout + verified.stderr


def test_truth_outside_pool_does_not_change_completeness(target, cache, tmp_path, entry):
    output = tmp_path / "outside"
    truth = target["base"] + 32
    result = capture(target, cache, output, entry=entry,
                     answers=[f"{truth:X}"])
    assert result.returncode == 0, result.stdout + result.stderr
    annotation = read_json(output / "annotation.json")
    assert annotation["label"] == "positive"
    assert annotation["in_initial_pool"] is False
    assert annotation["candidate_key"] is None
    assert annotation["recall_status"] == "not_in_pool"
    assert read_json(output / "capture.json")["complete"] is True
    assert read_json(output / "capture.json")["initial_candidates"] == 9001
    assert result.stdout.count("Known ground-truth address") == 1


def test_invalid_truth_fails_without_reclassifying_published_capture(target, cache, tmp_path, entry):
    output = tmp_path / "invalid-truth"
    result = capture(target, cache, output, entry=entry, answers=["-1", hex(target["truth"])])
    assert result.returncode != 0
    assert result.stdout.count("Known ground-truth address") == 1
    assert "FAILED:" in result.stdout
    assert read_json(output / "operation.json")["status"] == "FAILED"
    assert read_json(output / "operation.json")["capture_published"] is True
    assert read_json(output / "capture.json")["status"] == "CAPTURED"
    assert read_json(output / "capture.json")["complete"] is True
    assert read_json(output / "annotation.json")["status"] == "pending"
    load_dataset(output / "windows.cersnap")


def test_eof_retains_dataset_without_inventing_label(target, cache, tmp_path, entry):
    output = tmp_path / "unlabeled"
    result = capture(target, cache, output, entry=entry, answers=[])
    assert result.returncode == 0, result.stdout + result.stderr
    assert read_json(output / "capture.json")["status"] == "CAPTURED"
    assert read_json(output / "capture.json")["complete"] is True
    assert read_json(output / "operation.json")["status"] == "COMPLETED"
    annotation = read_json(output / "annotation.json")
    assert annotation["status"] == "unlabeled"
    assert annotation["reason"] == "input_ended"
    assert annotation["recall_status"] == "unassessed"
    assert annotation["ground_truth_address"] is None
    load_dataset(output / "windows.cersnap")


def test_annotation_can_be_explicitly_skipped(target, cache, tmp_path, entry):
    output = tmp_path / "skipped"
    result = capture(target, cache, output, entry=entry, answers=[""])
    assert result.returncode == 0, result.stdout + result.stderr
    assert read_json(output / "capture.json")["complete"] is True
    annotation = read_json(output / "annotation.json")
    assert annotation["status"] == "unlabeled"
    assert annotation["reason"] == "operator_skipped"
    assert annotation["recall_status"] == "unassessed"


def test_unreadable_window_keeps_candidate_and_reports_incomplete(target, cache, tmp_path, entry):
    output = tmp_path / "partial"
    result = capture(target, cache, output, entry=entry, start=target["base"], end=target["base"] + 8,
                     answers=[hex(target["boundary"])])
    assert result.returncode == 0, result.stdout + result.stderr
    summary = read_json(output / "capture.json")
    assert summary["initial_candidates"] == summary["captured_candidates"] == 1
    assert summary["discovery_complete"] is True
    assert summary["complete"] is False
    assert summary["capture_complete"] is False
    assert summary["region_metadata_complete"] is True
    assert summary["eligible_for_complete_pool_evaluation"] is True
    assert read_json(output / "operation.json")["status"] == "COMPLETED"
    assert read_json(output / "annotation.json")["in_initial_pool"] is True
    dataset = load_dataset(output / "windows.cersnap")
    assert dataset.frame(0)["stats"]["capture_complete"] is False
    assert dataset.frame(0)["stats"]["region_metadata_complete"] is True
    regions = dataset.frame(0)["regions"]
    assert len(regions) == 2
    assert [assert_region_matches_native(region, target)["protect"] for region in regions] == [0x01, 0x04]


@pytest.mark.parametrize("boundary", ["guard", "reserved"])
def test_window_preserves_cross_region_properties(target, cache, tmp_path, entry, boundary):
    address = target[f"{boundary}_truth"]
    output = tmp_path / boundary
    result = capture(target, cache, output, entry=entry, start=address, end=address + 4,
                     answers=[hex(address)])
    assert result.returncode == 0, result.stdout + result.stderr
    summary = read_json(output / "capture.json")
    assert summary["status"] == "CAPTURED" and summary["complete"] is False
    assert summary["capture_complete"] is False and summary["region_metadata_complete"] is True
    assert summary["initial_candidates"] == summary["captured_candidates"] == 1
    assert read_json(output / "annotation.json")["in_initial_pool"] is True
    dataset = load_dataset(output / "windows.cersnap")
    frame = dataset.frame(0)
    assert frame["stats"]["capture_complete"] is False
    assert frame["stats"]["region_metadata_complete"] is True
    metadata = dataset.window_regions(0, address - 16, 16 + 4 + 32)
    assert metadata["region_metadata_complete"] is True
    assert metadata["region_query_errors"] == []
    assert len(metadata["regions"]) == 2
    raw = [assert_region_matches_native(region, target) for region in metadata["regions"]]
    assert raw[0]["state"] == 0x1000 and raw[0]["protect"] == 0x04
    if boundary == "guard":
        assert raw[1]["state"] == 0x1000 and raw[1]["protect"] == 0x104
        assert raw[1]["valid_fields"] == 31
    else:
        assert raw[1]["state"] == 0x2000
        assert raw[1]["valid_fields"] == 29  # Reserved Protect is undefined.
        assert int(raw[1]["allocation_base"], 16) == target["reserved_allocation"]
        assert raw[1]["allocation_protect"] == 0x01
    assert not metadata["regions"][1]["readable"]


def test_zero_results_still_records_independent_truth(target, cache, tmp_path, entry):
    output = tmp_path / "empty"
    result = capture(target, cache, output, entry=entry, start=target["base"] + 32, end=target["base"] + 64)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (output / "initial-pool.bin").stat().st_size == 0
    assert read_json(output / "capture.json")["initial_candidates"] == 0
    assert read_json(output / "annotation.json")["in_initial_pool"] is False
    assert read_json(output / "capture.json")["complete"] is True
    assert read_json(output / "annotation.json")["recall_status"] == "not_in_pool"
    load_dataset(output / "windows.cersnap")


def test_existing_output_is_never_overwritten(target, cache, tmp_path, entry):
    output = tmp_path / "exists"
    output.mkdir()
    sentinel = output / "capture.json"
    sentinel.write_text("existing data", encoding="utf-8")
    result = capture(target, cache, output, entry=entry)
    assert result.returncode != 0
    assert sentinel.read_text(encoding="utf-8") == "existing data"
    assert not (output / "initial-pool.bin").exists()


def test_isolated_mode_rejected_before_capture(target, cache, tmp_path, entry):
    output = tmp_path / "isolated"
    result = capture(target, cache, output, entry=entry, mode="isolated")
    assert result.returncode != 0
    assert not output.exists()


def test_default_windows_and_alignment_include_every_candidate(target, cache, tmp_path, entry):
    output = tmp_path / "defaults"
    result = capture(target, cache, output, entry=entry, before="", after="", alignment="")
    assert result.returncode == 0, result.stdout + result.stderr
    request = read_json(output / "capture.json")["scan_request"]
    assert (request["before"], request["after"], request["alignment"]) == (256, 256, 1)
    assert read_json(output / "capture.json")["initial_candidates"] == 9001


@pytest.mark.parametrize("before,after,expected", [
    ("-1", "0", "unsigned number"), ("0", "0x10000000000000000", "overflowing"),
    (str(2**64 - 5), "0", "ADDRESS_OVERFLOW"),
])
def test_invalid_parameters_and_address_overflow_stop(target, cache, tmp_path, entry, before, after, expected):
    output = tmp_path / "bad-parameters"
    result = capture(target, cache, output, entry=entry, before=before, after=after)
    assert result.returncode != 0
    assert "FAILED:" in result.stdout and expected in result.stdout
    assert "Known ground-truth address" not in result.stdout
    if output.exists():
        assert read_json(output / "operation.json")["status"] == "FAILED"
        assert read_json(output / "capture.json")["status"] == "FAILED"
    else:
        assert not (output / "windows.cersnap").exists()


def test_default_process_scan_retains_all_fixture_candidates(target, cache, tmp_path):
    output = tmp_path / "whole-process"
    entry = (["dll", "run", str(Path(os.environ["CER_POOL_DLL"]).resolve())], os.environ.copy())
    result = capture(target, cache, output, entry=entry, before="", after="", alignment="",
                     start="", end="")
    # Default windows cross the fixture's no-access/guard/reserved boundaries.
    assert result.returncode == 0, result.stdout + result.stderr
    summary = read_json(output / "capture.json")
    assert summary["status"] == "CAPTURED", result.stdout + result.stderr
    assert summary["scan_request"]["start"] == "0x0000000000000000"
    assert summary["scan_request"]["end"] == "0xFFFFFFFFFFFFFFFF"
    assert summary["complete"] is False
    rows = [row[0] for row in struct.iter_unpack("<Q", (output / "initial-pool.bin").read_bytes())]
    assert rows == sorted(set(rows))
    assert summary["initial_candidates"] == summary["captured_candidates"] == len(rows)
    expected = {target["first"] + i * 8 for i in range(target["count"])}
    expected.update(target[key] for key in ("boundary", "guard_truth", "reserved_truth"))
    assert expected.issubset(rows)
    dataset = load_dataset(output / "windows.cersnap")
    assert [int(sample["address"], 16) for sample in dataset.iter_samples(0)] == rows
    assert dataset.frame(0)["stats"]["region_metadata_complete"] is True
    assert read_json(output / "annotation.json")["in_initial_pool"] is True


def test_dll_exports_and_build_receipt():
    dll_path = Path(os.environ["CER_POOL_DLL"])
    library = ctypes.WinDLL(str(dll_path))
    try:
        library.ce_script_abi_version.restype = ctypes.c_uint32
        assert library.ce_script_abi_version() == 3
        library.ce_script_main.argtypes = [ctypes.c_void_p]
        library.ce_script_main.restype = ctypes.c_int
        assert library.ce_script_main(None) == -1
        image = dll_path.read_bytes()
        pe = struct.unpack_from("<I", image, 0x3C)[0]
        assert image[pe:pe + 4] == b"PE\0\0"
        assert struct.unpack_from("<H", image, pe + 4)[0] == 0x8664
        assert struct.unpack_from("<H", image, pe + 22)[0] & 0x2000
        manifest = read_json(dll_path.with_name("build.json"))
        assert manifest["abi_version"] == 3
        assert manifest["required_snapshot_version"] == 3
        assert manifest["required_control_operation"] == "regions-query"
        assert manifest["collector_schema"] == "cer-initial-pool/v3"
        with zipfile.ZipFile(dll_path.with_name("cer_pool_snapshot.zip")) as package:
            assert set(package.namelist()) == {"cer_pool_snapshot.dll", "build.json", "nlohmann-json-LICENSE.txt"}
            assert package.read("cer_pool_snapshot.dll") == image
            assert json.loads(package.read("build.json")) == manifest
            assert package.read(manifest["runtime_license"]) == (ROOT / "src/vendor/nlohmann/LICENSE.MIT").read_bytes()
        for dependency in manifest["dependencies"]:
            assert dependency["sha256"].lower() == hashlib.sha256(Path(dependency["path"]).read_bytes()).hexdigest()
        assert manifest["dll_sha256"].lower() == hashlib.sha256(image).hexdigest()
        assert manifest["source_sha256"].lower() == hashlib.sha256((ROOT / "src/cer_pool_snapshot.cpp").read_bytes()).hexdigest()
        assert Path(manifest["cer_executable"]).resolve() == CER.resolve()
        assert manifest["cer_sha256"].lower() == hashlib.sha256(CER.read_bytes()).hexdigest()
        assert manifest["sdk_sha256"].lower() == hashlib.sha256(Path(manifest["sdk_header"]).read_bytes()).hexdigest()
        version = subprocess.run([str(CER), "--version"], capture_output=True, text=True, check=True, timeout=15)
        assert manifest["cer_version"] == version.stdout.strip()
    finally:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.FreeLibrary.argtypes = [ctypes.c_void_p]
        kernel.FreeLibrary.restype = ctypes.c_int
        assert kernel.FreeLibrary(library._handle)


def test_scalar_observation_crosses_payload_blocks(target, cache, tmp_path):
    output = tmp_path / "split-scalar"
    entry = (["dll", "run", str(Path(os.environ["CER_POOL_DLL"]).resolve())], os.environ.copy())
    address = target["first"]
    result = capture(target, cache, output, entry=entry, start=address, end=address + 4,
                     before=1024 * 1024 - 2, after=32, answers=[hex(address)])
    assert result.returncode == 0, result.stdout + result.stderr
    summary = read_json(output / "capture.json")
    assert summary["initial_candidates"] == 1
    assert summary["value_observations"]["unchanged"] == 1
    row = json.loads((output / "value-observations.jsonl").read_text(encoding="utf-8"))
    assert row["captured"]["bytes"] == row["discovery"]["bytes"] == struct.pack("<f", 100.0).hex()
    assert row["captured"]["valid"] == "01010101"
    assert len(row["captured"]["intervals"]) == 2
    load_dataset(output / "windows.cersnap")


def fault_entry(scenario):
    environment = os.environ.copy()
    environment["CER_POOL_TEST_SCENARIO"] = scenario
    return ["cpp", str(ROOT / "tests/fixtures/cer_pool_fault_driver.cpp"), "--profile", "release"], environment


@pytest.mark.parametrize("scenario,field", [("discovery-gap", "discovery_complete"),
                                           ("metadata-gap", "region_metadata_complete")])
def test_partial_discovery_and_region_queries_are_not_execution_failures(target, cache, tmp_path, scenario, field):
    output = tmp_path / scenario
    result = capture(target, cache, output, entry=fault_entry(scenario))
    assert result.returncode == 0, result.stdout + result.stderr
    summary = read_json(output / "capture.json")
    assert summary["status"] == "CAPTURED" and summary["complete"] is False
    assert summary[field] is False
    assert summary["capture_complete"] is True
    assert summary["eligible_for_complete_pool_evaluation"] is (scenario != "discovery-gap")
    assert summary["initial_candidates"] == summary["captured_candidates"] == 9001
    assert read_json(output / "operation.json")["status"] == "COMPLETED"
    frame = load_dataset(output / "windows.cersnap").frame(0)
    if scenario == "metadata-gap":
        assert frame["regions"] == []
        assert frame["region_query"]["errors"][0]["win32_code"] == 299
        assert summary["discovery_complete"] is True
    else:
        assert frame["stats"]["discovery_complete"] is False
        assert summary["region_metadata_complete"] is True


def test_known_free_region_is_not_a_query_failure(target, cache, tmp_path):
    output = tmp_path / "free-region"
    result = capture(target, cache, output, entry=fault_entry("known-free-region"))
    assert result.returncode == 0, result.stdout + result.stderr
    summary = read_json(output / "capture.json")
    assert summary["complete"] is True
    frame = load_dataset(output / "windows.cersnap").frame(0)
    assert frame["region_query"]["errors"] == []
    assert frame["regions"][0]["win32"]["valid_fields"] == 1
    assert frame["regions"][0]["win32"]["state"] == 0x10000


@pytest.mark.parametrize("scenario,expected", [
    ("checksum-failure", "FILE_VALIDATION_FAILED"),
    ("pool-mismatch", "POOL_SELECTION_MISMATCH"),
    ("identity-mismatch", "PROCESS_IDENTITY_MISMATCH"),
    ("save-failure", "FAILED"),
])
def test_hard_errors_stop_and_retain_published_files(target, cache, tmp_path, scenario, expected):
    output = tmp_path / scenario
    result = capture(target, cache, output, entry=fault_entry(scenario))
    assert result.returncode != 0
    assert expected in result.stdout + result.stderr
    assert "Known ground-truth address" not in result.stdout
    assert (output / "windows.cersnap/manifest.json").is_file()
    assert (output / "initial-pool.bin").is_file()
    operation = read_json(output / "operation.json")
    assert operation["status"] == "FAILED"
    assert operation["error"]
    if scenario == "save-failure":
        assert operation["capture_published"] is True
        assert read_json(output / "capture.json")["status"] == "CAPTURED"
        assert read_json(output / "capture.json")["complete"] is True
        load_dataset(output / "windows.cersnap")
    else:
        assert operation["capture_published"] is False
        assert read_json(output / "capture.json")["status"] == "FAILED"


@pytest.mark.parametrize("scenario,expected", [("value-change", "changed"), ("value-unreadable", "unknown")])
def test_value_observations_keep_change_separate_from_completeness(target, cache, tmp_path, scenario, expected):
    output = tmp_path / scenario
    result = capture(target, cache, output, entry=fault_entry(scenario))
    assert result.returncode == 0, result.stdout + result.stderr
    summary = read_json(output / "capture.json")
    rows = [json.loads(line) for line in (output / "value-observations.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 9001
    assert rows[0]["change_status"] == expected
    assert rows[0]["discovery"]["bytes"] == struct.pack("<f", 100.0).hex()
    assert summary["value_observations"][expected] == 1
    assert summary["value_observations"]["unchanged"] == 9000
    assert summary["value_observations"]["affects_completeness"] is False
    assert summary["discovery_complete"] is summary["region_metadata_complete"] is True
    if scenario == "value-change":
        assert rows[0]["captured"]["bytes"] == struct.pack("<f", 200.0).hex()
        assert rows[0]["captured"]["valid"] == "01010101"
        assert summary["complete"] is True
    else:
        assert rows[0]["captured"]["valid"] == "00010101"
        assert summary["capture_complete"] is summary["complete"] is False
    assert rows[0]["discovery"]["finished_us"] <= rows[0]["captured"]["intervals"][0]["started_us"]
    load_dataset(output / "windows.cersnap")


@pytest.mark.parametrize("unlabeled", [False, True])
def test_launcher_accepts_partial_capture_and_missing_annotation(target, tmp_path, unlabeled):
    output = tmp_path / "partial-launcher"
    entries = ["16", "32", "1", hex(target["base"]), hex(target["base"] + 8), str(output)]
    if not unlabeled:
        entries.append(hex(target["boundary"]))
    powershell = shutil.which("pwsh") or shutil.which("powershell")
    result = subprocess.run(
        [powershell, "-NoProfile", "-File", str(ROOT / "src/Invoke-CerPoolSnapshot.ps1"),
         "-CerPath", str(CER), "-TargetProcessId", str(target["pid"]), "-DllPath", os.environ["CER_POOL_DLL"]],
        input="\n".join(entries) + "\n", capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=200, cwd=ROOT, creationflags=subprocess.CREATE_NO_WINDOW)
    assert result.returncode == 0, result.stdout + result.stderr
    assert read_json(output / "capture.json")["capture_complete"] is False
    assert read_json(output / "operation.json")["status"] == "COMPLETED"
    assert read_json(output / "annotation.json")["status"] == ("unlabeled" if unlabeled else "labeled")


def test_powershell_launcher_uses_built_dll(target, tmp_path):
    # Copy the DLL to a Unicode/spaced path to exercise the direct DLL command.
    moved = tmp_path / "compiled 中文 & spaces"
    moved.mkdir()
    dll = moved / "capture.dll"
    shutil.copy2(os.environ["CER_POOL_DLL"], dll)
    output = tmp_path / "launcher-capture"
    entries = ["16", "32", "1", hex(target["start"]), hex(target["end"]),
               str(output), hex(target["truth"])]
    powershell = shutil.which("pwsh") or shutil.which("powershell")
    assert powershell
    result = subprocess.run(
        [powershell, "-NoProfile", "-File", str(ROOT / "src/Invoke-CerPoolSnapshot.ps1"),
         "-CerPath", str(CER), "-TargetProcessId", str(target["pid"]), "-DllPath", str(dll)],
        input="\n".join(entries) + "\n", capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=200, cwd=ROOT,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Loading capture DLL through CER dll run:" in result.stdout
    assert read_json(output / "capture.json")["captured_candidates"] == 9001
    assert read_json(output / "annotation.json")["in_initial_pool"] is True
    load_dataset(output / "windows.cersnap")
