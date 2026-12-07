"""Opt-in CER/MSVC tests, exclusively against an owned disposable process."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import zipfile

import pytest

from module2_pool_analysis import analyze_case, load_sdk, main as analyze

ROOT = Path(__file__).resolve().parents[1]
CER = Path(os.environ.get("CER_EXE", r"D:\Projects\cheat-engine-in-rust\target\dist\cer\cer.exe"))
DLL = Path(os.environ.get("CER_MODULE2_DLL", str(ROOT / "reports/2026-12-07/cer-module2-pool-dll/cer_module2_pool_snapshot.dll")))
PS = shutil.which("powershell.exe") or shutil.which("pwsh")
pytestmark = pytest.mark.skipif(sys.platform != "win32" or os.environ.get("CER_MODULE2_NATIVE_TESTS") != "1",
                                reason="Opt-in Windows CER integration")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


@pytest.fixture(scope="module")
def target():
    process = subprocess.Popen([sys.executable, str(ROOT / "tests/fixtures/module2_pool_target.py")],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        line = process.stdout.readline()
        assert line, process.stderr.read()
        info = json.loads(line)
        yield info
        process.stdin.write("get\n")
        process.stdin.flush()
        assert json.loads(process.stdout.readline()) == {"truth": "03000000", "readonly_truth": "03000000", "float_decoy": "00004040"}
    finally:
        process.communicate("exit\n", timeout=15)
        assert process.returncode == 0


@pytest.fixture(scope="module")
def sdk():
    return load_sdk(CER.parent / "sdk/python/cer_snapshot.py")


def capture(target, tmp_path, *, settings=None, truth="skip", output_name="capture", dll=DLL, environment=None, defaults=False):
    config = dict(schema="cer-module2-pool-config/v1", target_pid=target["pid"], value_type="u32", value=3,
                  before=16, after=32, alignment=1, start=f"0x{target['start']:016X}", end=f"0x{target['end']:016X}")
    if defaults:
        config = dict(schema="cer-module2-pool-config/v1", target_pid=target["pid"])
    config.update(settings or {})
    config_path = tmp_path / f"{output_name}.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    output = tmp_path / output_name
    result = subprocess.run([PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                             str(ROOT / "src/Invoke-CerModule2PoolSnapshot.ps1"), "-ConfigPath", str(config_path),
                             "-CerPath", str(CER), "-DllPath", str(dll), "-OutputDirectory", str(output)],
                            input="" if truth is None else truth + "\n", capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=180, cwd=ROOT,
                            creationflags=subprocess.CREATE_NO_WINDOW, env=environment)
    return result, output


def success(result):
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("entry", ["source", "package"])
def test_standard_startup_keeps_manual_configuration(target, tmp_path, sdk, entry):
    directory = tmp_path / "manual package"
    directory.mkdir()
    if entry == "package":
        with zipfile.ZipFile(DLL.with_suffix(".zip")) as package:
            package.extractall(directory)
        launcher = directory / "Invoke-CerModule2PoolSnapshot.ps1"
        arguments = []  # The released launcher discovers its adjacent DLL.
    else:
        launcher = ROOT / "src/Invoke-CerModule2PoolSnapshot.ps1"
        arguments = ["-DllPath", str(DLL)]
    # Neither an adjacent profile nor one in the working directory is implicit.
    for name in ("module2_pool_config.json", "module2_pool_config.example.json"):
        (directory / name).write_text("not an automatically selected config", encoding="utf-8")
    address = target["readonly"] + 128
    output = tmp_path / "manual capture"
    answers = [str(target["pid"]), "12", "20", "4", hex(address), hex(address + 4), str(output), hex(address)]
    result = subprocess.run([PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(launcher),
                             "-CerPath", str(CER), *arguments], input="\n".join(answers) + "\n",
                            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
                            cwd=directory, creationflags=subprocess.CREATE_NO_WINDOW)
    success(result)
    request = read(output / "request.json")
    assert (request["target_pid"], request["before"], request["after"], request["alignment"]) == (target["pid"], 12, 20, 4)
    assert int(request["start"], 16) == address and int(request["end"], 16) == address + 4
    prompts = ["Target PID:", "Window bytes before [", "Window bytes after [", "Scan alignment (",
               "Scan start, hexadecimal, inclusive [", "Scan end, hexadecimal, exclusive [", "New output directory ["]
    assert all(result.stdout.count(prompt) == 1 for prompt in prompts), result.stdout
    assert result.stdout.index("Capture finished:") < result.stdout.index("Known ground-truth address (")
    assert read(output / "annotation.json")["candidate_key"] == f"address:{address:016X}:04"
    assert read(output / "operation.json")["status"] == "COMPLETED"
    summary = analyze_case(output, sdk)
    assert summary["candidates"] == 1 and summary["annotation"]["in_initial_pool"] is True


def test_isolated_full_unaligned_pool_label_and_analysis(target, tmp_path, sdk):
    result, output = capture(target, tmp_path, truth=hex(target["truth"]), output_name="full pool 中文 spaces")
    success(result)
    capture_info, request = read(output / "capture.json"), read(output / "request.json")
    assert capture_info["initial_candidates"] == capture_info["captured_candidates"] == 9001
    assert capture_info["module"] == "module2" and capture_info["scan_request"]["value_type"] == "u32"
    assert capture_info["provenance"]["execution_mode"] == "isolated"
    assert capture_info["provenance"]["host_pid"] != target["pid"]
    assert capture_info["provenance"]["request_sha256"] == hashlib.sha256((output / "request.json").read_bytes()).hexdigest()
    assert request["cer_path"] == str(CER)
    assert read(output / "operation.json")["status"] == "COMPLETED"
    addresses = [row[0] for row in struct.iter_unpack("<Q", (output / "initial-pool.bin").read_bytes())]
    assert addresses == [target["first"] + i * 8 for i in range(9001)]
    dataset = sdk.Dataset(output / "windows.cersnap")
    dataset.verify()
    samples = list(dataset.iter_samples(0))
    assert all(sample["key"].endswith(":04") and sample["value"] == "3" for sample in samples)
    assert read(output / "annotation.json")["candidate_key"] == f"address:{target['truth']:016X}:04"
    summary = analyze_case(output, sdk)
    assert summary["value_changes"] == dict(changed=0, unchanged=9001, unknown=0)
    assert summary["neighborhood"]["4"]["zero"] == 9001
    assert "0" not in summary["neighborhood"]
    assert summary["annotation"]["neighborhood"]
    assert summary["window_bytes"] == dict(requested=9001 * 52, valid=9001 * 52, invalid=0)
    before = {p: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns) for p in output.rglob("*") if p.is_file()}
    for name in ("analysis-a", "analysis-b"):
        assert analyze(["--case", str(output), "--out", str(tmp_path / name), "--sdk-path", str(CER.parent / "sdk/python/cer_snapshot.py")]) == 0
    for name in ("summary.json", "summary.md"):
        assert (tmp_path / "analysis-a" / name).read_bytes() == (tmp_path / "analysis-b" / name).read_bytes()
    assert before == {p: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns) for p in before}


def test_readonly_memory_and_float_decoy(target, tmp_path, sdk):
    result, output = capture(target, tmp_path, settings=dict(start=hex(target["readonly"]), end=hex(target["readonly"] + 4096)), truth=hex(target["readonly_truth"]))
    success(result)
    summary = analyze_case(output, sdk)
    assert summary["candidates"] == 2 and summary["regions"]["writable"] == {"false": 2}
    result, output = capture(target, tmp_path, output_name="float-decoy", settings=dict(start=hex(target["float_decoy"]), end=hex(target["float_decoy"] + 4)))
    success(result)
    assert analyze_case(output, sdk)["candidates"] == 0


def test_default_full_process_scope_preserves_all_known_candidates(target, tmp_path, sdk):
    result, output = capture(target, tmp_path, defaults=True)
    success(result)
    info = read(output / "capture.json")
    query = info["scan_request"]
    assert (query["before"], query["after"], query["alignment"]) == (256, 256, 1)
    assert query["start"] == "0x0000000000000000" and query["end"] == "0xFFFFFFFFFFFFFFFF"
    dataset = sdk.Dataset(output / "windows.cersnap")
    dataset.verify()
    addresses = {int(sample["address"], 16) for sample in dataset.iter_samples(0)}
    expected = {target["first"] + index * 8 for index in range(9001)}
    expected.update(target[key] for key in ("boundary", "guard_truth", "reserved_truth", "readonly_truth"))
    assert expected <= addresses and target["readonly"] + 128 in addresses
    assert target["float_decoy"] not in addresses


@pytest.mark.parametrize("boundary", ["boundary", "guard_truth", "reserved_truth"])
def test_cross_region_partial_windows_retain_candidates(target, tmp_path, sdk, boundary):
    address = target[boundary]
    result, output = capture(target, tmp_path, settings=dict(start=hex(address), end=hex(address + 4)), truth=hex(address))
    success(result)
    info = read(output / "capture.json")
    assert info["discovery_complete"] and info["region_metadata_complete"] and not info["capture_complete"]
    summary = analyze_case(output, sdk)
    assert summary["candidates"] == 1 and summary["window_bytes"]["invalid"] > 0
    assert summary["annotation"]["in_initial_pool"] is True
    regions = sdk.Dataset(output / "windows.cersnap").frame(0)["regions"]
    assert len(regions) >= 2
    assert any(not (region["win32"]["valid_fields"] & 2) for region in regions) if boundary == "reserved_truth" else True


@pytest.mark.parametrize("truth,status,recall,exit_ok", [("skip", "unlabeled", "unassessed", True),
                                                          (None, "unlabeled", "unassessed", True),
                                                          ("1", "labeled", "not_in_pool", True),
                                                          ("not-hex", "pending", "unassessed", False)])
def test_post_capture_annotation_states(target, tmp_path, truth, status, recall, exit_ok):
    result, output = capture(target, tmp_path, settings=dict(start=hex(target["first"]), end=hex(target["first"] + 4)), truth=truth)
    assert (result.returncode == 0) is exit_ok, result.stdout + result.stderr
    assert read(output / "capture.json")["status"] == "CAPTURED"
    annotation = read(output / "annotation.json")
    assert annotation["status"] == status and annotation["recall_status"] == recall
    assert read(output / "operation.json")["status"] == ("COMPLETED" if exit_ok else "FAILED")


@pytest.mark.parametrize("settings", [dict(value=3.0, value_type="f32"), dict(value=4), dict(alignment=0),
                                       dict(before="0xffffffffffffffff"), dict(start="0x100", end="0x100")])
def test_bad_configuration_does_not_publish_capture(target, tmp_path, settings):
    result, output = capture(target, tmp_path, settings=settings)
    assert result.returncode != 0
    assert not output.exists()


def test_existing_directory_not_overwritten(target, tmp_path):
    output = tmp_path / "capture"
    output.mkdir()
    sentinel = output / "keep.txt"
    sentinel.write_text("keep", encoding="utf-8")
    result, _ = capture(target, tmp_path)
    assert result.returncode != 0 and sentinel.read_text() == "keep"
    assert list(output.iterdir()) == [sentinel]


def test_package_and_abi():
    library = ctypes.WinDLL(str(DLL))
    try:
        library.ce_script_abi_version.restype = ctypes.c_uint32
        library.ce_script_main.argtypes = [ctypes.c_void_p]
        library.ce_script_main.restype = ctypes.c_int
        assert library.ce_script_abi_version() == 3 and library.ce_script_main(None) == -1
    finally:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.FreeLibrary.argtypes = [ctypes.c_void_p]
        assert kernel.FreeLibrary(library._handle)
    build = read(DLL.with_name("build.json"))
    assert build["module"] == "module2" and build["execution_mode"] == "isolated" and build["value"] == 3
    assert build["dll_sha256"].lower() == hashlib.sha256(DLL.read_bytes()).hexdigest()
    for item in build["dependencies"]:
        assert item["sha256"].lower() == hashlib.sha256(Path(item["path"]).read_bytes()).hexdigest()
    with zipfile.ZipFile(DLL.with_suffix(".zip")) as package:
        assert {"cer_module2_pool_snapshot.dll", "Invoke-CerModule2PoolSnapshot.ps1", "module2_pool_config.example.json",
                "module2_pool_analysis.py", "README.md", "LICENSE", "nlohmann-json-LICENSE.txt", "build.json"} == set(package.namelist())
        for item in build["package_files"]:
            assert item["sha256"].lower() == hashlib.sha256(package.read(item["name"])).hexdigest()


def test_launcher_restores_environment_and_cli_overrides_config(target, tmp_path):
    output = tmp_path / "environment"
    config = tmp_path / "config.json"
    config.write_text(json.dumps(dict(schema="cer-module2-pool-config/v1", target_pid=2147483647,
                                     start=hex(target["first"]), end=hex(target["first"] + 4), before=0, after=0,
                                     dll_path="missing.dll", cer_path="missing.exe", output_directory="must-not-be-used")), encoding="utf-8")
    # All command paths are provided as environment values, not interpolated shell code.
    env = dict(os.environ, M2_CONFIG=str(config), M2_PID=str(target["pid"]), M2_CER=str(CER), M2_DLL=str(DLL),
               M2_OUT=str(output), M2_LAUNCHER=str(ROOT / "src/Invoke-CerModule2PoolSnapshot.ps1"))
    command = "$env:CER_MODULE2_POOL_REQUEST = 'preserve-existing-value'; & $env:M2_LAUNCHER -ConfigPath $env:M2_CONFIG -TargetProcessId ([int]$env:M2_PID) -CerPath $env:M2_CER -DllPath $env:M2_DLL -OutputDirectory $env:M2_OUT; if ($env:CER_MODULE2_POOL_REQUEST -ne 'preserve-existing-value') { throw 'Environment was not restored' }"
    result = subprocess.run([PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command], input="skip\n", capture_output=True,
                            text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
    success(result)
    assert read(output / "request.json")["target_pid"] == target["pid"]


@pytest.fixture(scope="module")
def fault_cache(tmp_path_factory):
    return tmp_path_factory.mktemp("fault-cache")


def creation_time(pid):
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x1000, False, pid)
    assert handle
    try:
        times = [wintypes.FILETIME() for _ in range(4)]
        assert kernel.GetProcessTimes(handle, *[ctypes.byref(value) for value in times])
        return times[0].dwLowDateTime | times[0].dwHighDateTime << 32
    finally:
        kernel.CloseHandle(handle)


def fault_capture(target, tmp_path, fault_cache, scenario, *, timeout=30000):
    output = tmp_path / scenario
    output.mkdir()
    request = dict(schema="cer-module2-pool-request/v1", module="module2", run_id="owned-fixture-" + scenario,
                   value_type="u32", value=3, target_pid=target["pid"], target_creation_time=str(creation_time(target["pid"])),
                   before=16, after=32, alignment=1, start=f"0x{target['first']:016X}", end=f"0x{target['first'] + 4:016X}",
                   output_directory=str(output), timeout_minutes=120, cer_path=str(CER),
                   cer_sha256=hashlib.sha256(CER.read_bytes()).hexdigest(), dll_path=str(DLL),
                   dll_sha256=hashlib.sha256(DLL.read_bytes()).hexdigest())
    (output / "request.json").write_text(json.dumps(request), encoding="utf-8")
    environment = dict(os.environ, CER_MODULE2_POOL_REQUEST=str(output / "request.json"), CER_MODULE2_TEST_SCENARIO=scenario)
    result = subprocess.run([str(CER), "--pid", str(target["pid"]), "cpp", str(ROOT / "tests/fixtures/module2_pool_fault_driver.cpp"),
                             "--mode", "isolated", "--profile", "release", "--timeout-ms", str(timeout), "--cache", str(fault_cache)],
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace",
                            timeout=90, cwd=ROOT, env=environment, creationflags=subprocess.CREATE_NO_WINDOW)
    return result, output


@pytest.mark.parametrize("scenario,field", [("discovery-gap", "discovery_complete"), ("metadata-gap", "region_metadata_complete")])
def test_native_partial_observations_are_not_execution_failure(target, tmp_path, fault_cache, sdk, scenario, field):
    result, output = fault_capture(target, tmp_path, fault_cache, scenario)
    success(result)
    assert read(output / "capture.json")[field] is False
    summary = analyze_case(output, sdk)
    assert summary["completeness"][field] is False and summary["candidates"] == 1


@pytest.mark.parametrize("scenario,change", [("value-change", "changed"), ("value-unreadable", "unknown")])
def test_scalar_changes_and_invalid_bytes_keep_pool_members(target, tmp_path, fault_cache, sdk, scenario, change):
    result, output = fault_capture(target, tmp_path, fault_cache, scenario)
    success(result)
    summary = analyze_case(output, sdk)
    assert summary["candidates"] == 1 and summary["value_changes"][change] == 1
    if change == "unknown":
        assert summary["scalar_bytes"]["invalid"] == 1
    else:
        assert summary["completeness"]["complete"] is True


@pytest.mark.parametrize("scenario", ["checksum-failure", "identity-mismatch", "pool-mismatch", "request-identity", "save-failure"])
def test_native_hard_errors_preserve_evidence(target, tmp_path, fault_cache, scenario):
    result, output = fault_capture(target, tmp_path, fault_cache, scenario)
    assert result.returncode != 0
    operation = read(output / "operation.json")
    assert operation["status"] == "FAILED"
    assert read(output / "capture.json")["status"] == ("CAPTURED" if scenario == "save-failure" else "FAILED")
    assert operation["capture_published"] is (scenario == "save-failure")


@pytest.mark.parametrize("scenario", ["timeout", "host-exit", "timeout-after-publication"])
def test_isolated_host_interruption_does_not_claim_completion(target, tmp_path, fault_cache, scenario):
    result, output = fault_capture(target, tmp_path, fault_cache, scenario, timeout=6000)
    assert result.returncode != 0
    operation = read(output / "operation.json")
    assert operation["status"] != "COMPLETED"
    if scenario == "timeout-after-publication":
        assert read(output / "capture.json")["status"] == "CAPTURED"
        assert read(output / "annotation.json")["status"] == "pending"


def test_analysis_rejects_changed_pool_and_module_type(target, tmp_path, sdk):
    result, output = capture(target, tmp_path, settings=dict(start=hex(target["first"]), end=hex(target["first"] + 4)))
    success(result)
    pool = output / "initial-pool.bin"
    original = pool.read_bytes()
    pool.write_bytes(bytes([original[0] ^ 1]) + original[1:])
    with pytest.raises(ValueError, match="checksum"):
        analyze_case(output, sdk)
    pool.write_bytes(original)
    path = output / "capture.json"
    capture_info = read(path)
    capture_info["scan_request"]["value_type"] = "f32"
    path.write_text(json.dumps(capture_info), encoding="utf-8")
    with pytest.raises(ValueError, match="integer"):
        analyze_case(output, sdk)


def test_undefined_region_fields_are_unknown(target, tmp_path, fault_cache, sdk):
    result, output = fault_capture(target, tmp_path, fault_cache, "known-free-region")
    success(result)
    summary = analyze_case(output, sdk)
    assert summary["regions"]["state"] == {"65536": 1}
    assert summary["regions"]["protect"] == {"unknown": 1}
    assert summary["completeness"]["region_metadata_complete"] is True


def test_multi_case_report_retains_partial_cases(target, tmp_path, sdk):
    result, full = capture(target, tmp_path, settings=dict(start=hex(target["first"]), end=hex(target["first"] + 4)), output_name="full")
    success(result)
    result, partial = capture(target, tmp_path, settings=dict(start=hex(target["boundary"]), end=hex(target["boundary"] + 4)), output_name="partial")
    success(result)
    assert analyze(["--case", str(full), "--case", str(partial), "--out", str(tmp_path / "combined"),
                    "--sdk-path", str(CER.parent / "sdk/python/cer_snapshot.py")]) == 0
    report = read(tmp_path / "combined/summary.json")
    assert report["aggregate"]["candidates"] == 2 and report["aggregate"]["complete_cases"] == 1
    assert [case["completeness"]["complete"] for case in report["cases"]] == [True, False]


@pytest.mark.parametrize("scenario", ["host-exit", "timeout-after-publication"])
def test_launcher_records_native_interruption_and_restores_environment(target, tmp_path, fault_cache, scenario):
    seed_result, seed = fault_capture(target, tmp_path, fault_cache, "host-exit")
    assert seed_result.returncode != 0
    driver = Path(read(seed / "request.json")["dll_path"])
    config = tmp_path / "launcher-config.json"
    output = tmp_path / "launcher-interrupted"
    config.write_text(json.dumps(dict(schema="cer-module2-pool-config/v1", target_pid=target["pid"], timeout_minutes=1,
                                     start=hex(target["first"]), end=hex(target["first"] + 4), before=16, after=32)), encoding="utf-8")
    env = dict(os.environ, M2_CONFIG=str(config), M2_CER=str(CER), M2_DLL=str(driver), M2_OUT=str(output),
               M2_LAUNCHER=str(ROOT / "src/Invoke-CerModule2PoolSnapshot.ps1"), CER_MODULE2_TEST_SCENARIO=scenario)
    command = "$env:CER_MODULE2_POOL_REQUEST = 'keep-on-failure'; $failed = $false; try { & $env:M2_LAUNCHER -ConfigPath $env:M2_CONFIG -CerPath $env:M2_CER -DllPath $env:M2_DLL -OutputDirectory $env:M2_OUT } catch { $failed = $true; Write-Output $_.Exception.Message }; if (-not $failed -or $env:CER_MODULE2_POOL_REQUEST -ne 'keep-on-failure') { throw 'Failure/environment contract mismatch' }"
    result = subprocess.run([PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace",
                            env=env, cwd=ROOT, timeout=90, creationflags=subprocess.CREATE_NO_WINDOW)
    success(result)
    assert (output / "operation.json").is_file(), result.stdout + result.stderr
    operation = read(output / "operation.json")
    assert operation["status"] == "INTERRUPTED"
    assert operation["capture_published"] is (scenario == "timeout-after-publication")
    if operation["capture_published"]:
        assert read(output / "capture.json")["status"] == "CAPTURED"
