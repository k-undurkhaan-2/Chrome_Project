"""Opt-in native quick-preset tests; build with -Quick and set CER_POOL_QUICK_DLL."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import zipfile

import pytest

from test_cer_pool_snapshot import CER, ROOT, load_dataset, pytestmark, read_json, target


@pytest.fixture(scope="module")
def quick_dll():
    location = os.environ.get("CER_POOL_QUICK_DLL")
    assert location, "Build with -Quick and set CER_POOL_QUICK_DLL"
    path = Path(location).resolve()
    assert path.is_file(), path
    return path


def powershell_command(launcher, *arguments):
    powershell = shutil.which("pwsh") or shutil.which("powershell")
    assert powershell
    return [powershell, "-NoProfile", "-File", str(launcher), *arguments]


def invoke(command, cwd, answer):
    return subprocess.run(
        command, input=answer, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=200, cwd=cwd, creationflags=subprocess.CREATE_NO_WINDOW,
    )


def output_directory(result):
    matched = re.search(r"^Output: (.+)$", result.stdout, re.MULTILINE)
    assert matched, result.stdout + result.stderr
    return Path(matched.group(1).strip())


def direct_command(target, quick_dll):
    return [str(CER), "--pid", str(target["pid"]), "dll", "run", str(quick_dll),
            "--mode", "inproc", "--timeout-ms", "180000"]


@pytest.mark.parametrize("entry", ["dll", "packaged-launcher", "source-launcher"])
def test_quick_full_pool_needs_only_post_capture_truth(target, quick_dll, tmp_path, entry):
    if entry == "dll":
        command = direct_command(target, quick_dll)
        expected_root = tmp_path
    else:
        if entry == "packaged-launcher":
            # A copied package must keep using its recorded output root even
            # when launched from an unrelated working directory on a later day.
            package = tmp_path / "quick 中文 & spaces"
            package.mkdir()
            for name in (quick_dll.name, "build.json", "Invoke-CerPoolQuick.ps1"):
                shutil.copy2(quick_dll.with_name(name), package / name)
            launcher = package / "Invoke-CerPoolQuick.ps1"
        else:
            launcher = ROOT / "src/Invoke-CerPoolQuick.ps1"
        command = powershell_command(launcher, "-Action", "Start", "-TargetProcessId",
                                     str(target["pid"]), "-CerPath", str(CER))
        expected_root = ROOT
    # The very first line of input is the truth: any setup prompt would consume
    # it and either fail or leave the completed capture without its positive label.
    result = invoke(command, tmp_path, hex(target["truth"]) + "\n")
    assert result.returncode == 0, result.stdout + result.stderr
    output = output_directory(result)
    assert output.parent.parent == expected_root / "reports"
    assert re.fullmatch(r"cer-pool-\d{6}-\d+-\d+", output.name)
    assert result.stdout.count("true_addr (hexadecimal;") == 1
    assert result.stdout.index("Capture finished.") < result.stdout.index("true_addr (hexadecimal;")
    for prompt in ("Window bytes before", "Window bytes after", "Scan alignment",
                   "Scan start,", "Scan end,", "New output directory", "Target PID"):
        assert prompt not in result.stdout
    summary = read_json(output / "capture.json")
    assert summary["collector_mode"] == "quick"
    assert summary["scan_request"] == {
        "value_type": "f32", "value": "100", "mode": "exact", "epsilon": 0,
        "before": 256, "after": 256, "alignment": 1,
        "start": "0x0000000000000000", "end": "0xFFFFFFFFFFFFFFFF",
    }
    rows = [row[0] for row in struct.iter_unpack("<Q", (output / "initial-pool.bin").read_bytes())]
    expected = {target["first"] + i * 8 for i in range(target["count"])}
    expected.update(target[key] for key in ("boundary", "guard_truth", "reserved_truth"))
    assert rows == sorted(set(rows))
    assert expected.issubset(rows)
    assert summary["initial_candidates"] == summary["captured_candidates"] == len(rows)
    assert summary["status"] == "CAPTURED"
    # The fixture deliberately includes windows crossing no-access/guard/reserve.
    assert summary["capture_complete"] is False
    assert summary["region_metadata_complete"] is True
    assert summary["eligible_for_complete_pool_evaluation"] == summary["discovery_complete"]
    dataset = load_dataset(output / "windows.cersnap")
    assert [int(sample["address"], 16) for sample in dataset.iter_samples(0)] == rows
    assert read_json(output / "snapshot-request.json")["before"] == 256
    assert read_json(output / "snapshot-request.json")["after"] == 256
    assert read_json(output / "operation.json")["status"] == "COMPLETED"
    annotation = read_json(output / "annotation.json")
    assert annotation["status"] == "labeled"
    assert annotation["recall_status"] == "in_pool"
    assert int(annotation["ground_truth_address"], 16) == target["truth"]


@pytest.mark.parametrize("answer, expected", [("skip\n", "unlabeled"), ("", "unlabeled"),
                                             ("not-an-address\n", "pending")])
def test_quick_annotation_keeps_published_capture(target, quick_dll, tmp_path, answer, expected):
    result = invoke(direct_command(target, quick_dll), tmp_path, answer)
    assert (result.returncode == 0) == (expected == "unlabeled"), result.stdout + result.stderr
    output = output_directory(result)
    assert read_json(output / "capture.json")["status"] == "CAPTURED"
    operation = read_json(output / "operation.json")
    assert operation["capture_published"] is True
    assert operation["status"] == ("COMPLETED" if expected == "unlabeled" else "FAILED")
    annotation = read_json(output / "annotation.json")
    assert annotation["status"] == expected
    assert annotation["recall_status"] == "unassessed"
    load_dataset(output / "windows.cersnap")


@pytest.mark.parametrize("arguments", [[], ["-TargetProcessId", "0"], ["-TargetProcessId", "-1"]])
def test_quick_launcher_requires_pid_without_prompt(quick_dll, tmp_path, arguments):
    result = invoke(powershell_command(quick_dll.with_name("Invoke-CerPoolQuick.ps1"),
                                      "-Action", "Start", *arguments), tmp_path, "")
    assert result.returncode != 0
    assert "TargetProcessId" in result.stdout + result.stderr
    assert "Target PID" not in result.stdout
    assert "Starting quick pool capture" not in result.stdout
    assert "Output: " not in result.stdout


@pytest.mark.parametrize("fault", ["dll_sha256", "collector_mode"])
def test_quick_launcher_rejects_wrong_package(target, quick_dll, tmp_path, fault):
    for name in (quick_dll.name, "Invoke-CerPoolQuick.ps1"):
        shutil.copy2(quick_dll.with_name(name), tmp_path / name)
    manifest = read_json(quick_dll.with_name("build.json"))
    manifest[fault] = "0" * 64 if fault == "dll_sha256" else "interactive"
    (tmp_path / "build.json").write_text(json.dumps(manifest), encoding="utf-8")
    result = invoke(powershell_command(tmp_path / "Invoke-CerPoolQuick.ps1", "-Action", "Start",
                                      "-TargetProcessId", str(target["pid"]), "-CerPath", str(CER)), tmp_path, "")
    assert result.returncode != 0
    assert "FILE_VALIDATION_FAILED" in result.stdout + result.stderr
    assert "Starting quick pool capture" not in result.stdout
    assert "Output: " not in result.stdout


def test_quick_package_exports_and_receipt(quick_dll):
    library = ctypes.WinDLL(str(quick_dll))
    try:
        library.ce_script_abi_version.restype = ctypes.c_uint32
        assert library.ce_script_abi_version() == 3
        library.ce_script_main.argtypes = [ctypes.c_void_p]
        library.ce_script_main.restype = ctypes.c_int
        assert library.ce_script_main(None) == -1
    finally:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.FreeLibrary.argtypes = [ctypes.c_void_p]
        kernel.FreeLibrary.restype = ctypes.c_int
        assert kernel.FreeLibrary(library._handle)
    manifest = read_json(quick_dll.with_name("build.json"))
    assert manifest["collector_mode"] == "quick"
    assert manifest["compiler_defines"] == ["/DCER_POOL_SNAPSHOT_QUICK=1"]
    assert Path(manifest["working_directory"]) == ROOT
    assert manifest["dll_sha256"].lower() == hashlib.sha256(quick_dll.read_bytes()).hexdigest()
    for key, source in (("source", ROOT / "src/cer_pool_snapshot.cpp"),
                        ("launcher", ROOT / "src/Invoke-CerPoolQuick.ps1"),
                        ("cer", CER), ("sdk", Path(manifest["sdk_header"]))):
        assert manifest[key + "_sha256"].lower() == hashlib.sha256(source.read_bytes()).hexdigest()
    with zipfile.ZipFile(quick_dll.with_suffix(".zip")) as package:
        assert set(package.namelist()) == {quick_dll.name, "build.json", "Invoke-CerPoolQuick.ps1",
                                          "nlohmann-json-LICENSE.txt"}
        for name in package.namelist():
            assert package.read(name) == quick_dll.with_name(name).read_bytes()
