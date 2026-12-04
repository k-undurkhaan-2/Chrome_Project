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
    assert summary["status"] == "captured"
    assert summary["complete"] is True
    assert summary["initial_candidates"] == summary["captured_candidates"] == 9001
    assert summary["scan_request"]["value_type"] == "f32"
    assert summary["scan_request"]["value"] == "100"
    assert summary["schema"] == "cer-initial-pool/v2"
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


def test_truth_outside_pool_and_invalid_hex_reprompt(target, cache, tmp_path, entry):
    output = tmp_path / "outside"
    truth = target["base"] + 32
    result = capture(target, cache, output, entry=entry,
                     answers=["", "-1", "0x10000000000000000", "0x12xyz", f"{truth:X}"])
    assert result.returncode == 0, result.stdout + result.stderr
    annotation = read_json(output / "annotation.json")
    assert annotation["label"] == "positive"
    assert annotation["in_initial_pool"] is False
    assert annotation["candidate_key"] is None
    assert read_json(output / "capture.json")["initial_candidates"] == 9001
    assert result.stdout.count("Known ground-truth address") == 5


def test_eof_retains_dataset_without_inventing_label(target, cache, tmp_path, entry):
    output = tmp_path / "unlabeled"
    result = capture(target, cache, output, entry=entry, answers=[])
    assert result.returncode != 0
    assert read_json(output / "capture.json")["status"] == "captured"
    annotation = read_json(output / "annotation.json")
    assert annotation["status"] == "pending"
    assert annotation["ground_truth_address"] is None
    load_dataset(output / "windows.cersnap")


def test_unreadable_window_keeps_candidate_and_reports_incomplete(target, cache, tmp_path, entry):
    output = tmp_path / "partial"
    result = capture(target, cache, output, entry=entry, start=target["base"], end=target["base"] + 8,
                     answers=[hex(target["boundary"])])
    assert result.returncode != 0
    summary = read_json(output / "capture.json")
    assert summary["initial_candidates"] == summary["captured_candidates"] == 1
    assert summary["discovery_complete"] is True
    assert summary["complete"] is False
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
    assert result.returncode != 0  # Missing bytes must not be hidden by complete metadata.
    summary = read_json(output / "capture.json")
    assert summary["status"] == "captured" and summary["complete"] is False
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


def test_default_process_scan_retains_all_fixture_candidates(target, cache, tmp_path):
    output = tmp_path / "whole-process"
    entry = (["dll", "run", str(Path(os.environ["CER_POOL_DLL"]).resolve())], os.environ.copy())
    result = capture(target, cache, output, entry=entry, before="", after="", alignment="",
                     start="", end="")
    # Default windows cross the fixture's no-access/guard/reserved boundaries.
    assert result.returncode != 0, result.stdout + result.stderr
    summary = read_json(output / "capture.json")
    assert summary["status"] == "captured", result.stdout + result.stderr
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
