"""Release boundaries and portable CT behavior; no application target access."""
from importlib import import_module
import hashlib
import json
import os
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET
from zipfile import ZipFile

import pytest

from prepare_ce_mvp import MODULES, package
from test_ce_mvp_native import blocks, native, prepared  # noqa: F401 - shared CE API fixtures

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
SHA = "1" * 40
CT_FILES = {"ce_mvp.local.CT", "ce_mvp_config.local.lua", "ce_mvp_config.example.lua",
            "README.md", "LICENSE", "build.json"}
CPP_FILES = {"cer_id1.dll", "cer_id1.json", "Invoke-CerId1.ps1", "build.json",
             "algorithm.json", "README.md", "LICENSE", "nlohmann-json-LICENSE.txt"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def release_source(tmp_path):
    repository = tmp_path / "source"
    inputs = ["src/ce_mvp.CT", "src/prepare_ce_mvp.py", "src/ce_mvp_config.example.lua",
              "src/id1/version.hpp", "src/id1/algorithm.json", "docs/ce_mvp_quickstart.md",
              "LICENSE", *("src/" + name for name in MODULES)]
    for name in inputs:
        target = repository / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / name).read_bytes())
    return repository / "src"


def test_release_uses_public_config_and_complete_manifest(release_source, tmp_path):
    private = release_source / "ce_mvp_config.local.lua"
    private.write_text("PRIVATE_CONFIG_MUST_NOT_BE_SHIPPED", encoding="utf-8")
    output = tmp_path / "package"
    archive = package(release_source, output, "2.1.0", SHA)
    with ZipFile(archive) as bundle:
        assert bundle.testzip() is None and set(bundle.namelist()) == CT_FILES
        expected = (release_source / "ce_mvp_config.example.lua").read_bytes()
        assert bundle.read("ce_mvp_config.local.lua") == bundle.read("ce_mvp_config.example.lua") == expected
        lua = import_module("lupa.lua53").LuaRuntime()
        config = lua.execute(expected.decode("utf-8"))
        assert (config.target_pid, config.write_value, config.monitor_interval_ms,
                config.scan_timeout_ms, config.scan.target_value_float) == (0, 1250, 100, 120000, 100)
        receipt = json.loads(bundle.read("build.json"))
        assert (receipt["version"], receipt["package_kind"], receipt["source_commit"],
                receipt["lua_version"]) == ("2.1.0", "release", SHA, "5.3")
        assert receipt["algorithm"] == json.loads((release_source / "id1/algorithm.json").read_text())
        assert receipt["config_resolution"] == "opened_table_directory"
        for name, value in receipt["sources"].items():
            assert digest((release_source.parent / name).read_bytes()) == value
        assert set(receipt["files"]) == CT_FILES - {"build.json"}
        for name, value in receipt["files"].items():
            assert digest(bundle.read(name)) == value
        assert receipt["table_sha256"] == digest(bundle.read("ce_mvp.local.CT"))
        root = ET.fromstring(bundle.read("ce_mvp.local.CT"))
        assert root.find("LuaScript") is None
        script = blocks(root, 1)[0]
        assert "local config_path=''" in script
        prefix = script[script.index("local sources="):script.index("assert(config_path")]
        embedded = lua.execute(prefix + "\nreturn sources")
        assert set(embedded) == set(MODULES)
        for name in MODULES:
            assert embedded[name] == (release_source / name).read_text(encoding="utf-8")
    assert private.read_text() == "PRIVATE_CONFIG_MUST_NOT_BE_SHIPPED"


def test_release_refuses_nonempty_directory(tmp_path):
    private = tmp_path / "ce_mvp_config.local.lua"
    private.write_text("keep me", encoding="utf-8")
    with pytest.raises(ValueError, match="RELEASE_OUTPUT_NOT_EMPTY"):
        package(SRC, tmp_path, "2.1.0", SHA)
    assert list(tmp_path.iterdir()) == [private] and private.read_text() == "keep me"


@pytest.mark.parametrize("version,sha,error", [
    ("2.1.1", SHA, "RELEASE_METADATA_MISMATCH"),
    ("2.1.0-alpha", SHA, "INVALID_RELEASE_VERSION"),
    ("2.1.0", "bad", "INVALID_SOURCE_COMMIT"),
])
def test_release_rejects_invalid_metadata_before_writing(tmp_path, version, sha, error):
    output = tmp_path / "output"
    with pytest.raises(ValueError, match=error):
        package(SRC, output, version, sha)
    assert not output.exists()


def use_release(lua, w, tmp_path):
    archive = package(SRC, tmp_path / "build", "2.1.0", SHA)
    moved = tmp_path / "moved 中文 folder"
    with ZipFile(archive) as bundle:
        bundle.extractall(moved)
    config = moved / "ce_mvp_config.local.lua"
    config.write_text(config.read_text(encoding="utf-8").replace("target_pid = 0", "target_pid = 101"), encoding="utf-8")
    def read_file(path):
        try:
            return True, Path(path).read_bytes().decode("utf-8")
        except OSError as exc:
            return False, str(exc)
    w.env.createMemoryStream = lua.eval("""function(w,read)
      return function()
        local text
        local stream={Size=0}
        stream.loadFromFileNoError=function(path)
          w.config_path=path
          local ok,value=read(path)
          if not ok then return false,value end
          text=value; stream.Size=#text; return true
        end
        stream.readString=function(size) assert(size==#text); return text end
        stream.destroy=function() w.config_closed=true end
        return stream
      end
    end""")(w, read_file)
    root = ET.parse(moved / "ce_mvp.local.CT").getroot()
    w.scripts = lua.table_from({i: lua.table_from(blocks(root, i)) for i in (1, 2)})
    w.filename = (moved / "ce_mvp.local.CT").as_posix()
    return moved


def test_release_relocates_and_uses_sibling_config(native, tmp_path):
    lua, w = native
    moved = use_release(lua, w, tmp_path)
    w.object(); w.start(); w.until_state("MONITORING")
    assert w.config_path == (moved / "ce_mvp_config.local.lua").as_posix()
    assert w.config_closed and w.status().target_value == 1250
    w.stop(); before = w.opens
    (moved / "ce_mvp_config.local.lua").unlink()
    with pytest.raises(Exception):
        w.start()
    assert w.opens == before


@pytest.mark.parametrize("prefix", ["\ufeff", "\ufeff#!/usr/bin/lua\n"])
def test_portable_config_preserves_loadfile_text_handling(native, tmp_path, prefix):
    lua, w = native
    moved = use_release(lua, w, tmp_path)
    config = moved / "ce_mvp_config.local.lua"
    config.write_text(prefix + config.read_text(encoding="utf-8"), encoding="utf-8")
    original_loader = w.env.loadfile
    w.object(); w.start(); w.until_state("MONITORING")
    assert lua.eval("function(a,b) return a==b end")(w.env.loadfile, original_loader)
    assert w.config_closed


@pytest.mark.parametrize("filename", ["", "relative/table.CT", "missing_property"])
def test_release_never_falls_back_to_build_machine(native, tmp_path, filename):
    lua, w = native
    use_release(lua, w, tmp_path)
    w.filename = filename
    if filename == "missing_property":
        w.env.getMainForm = lua.eval("function() return {} end")
    with pytest.raises(Exception, match="CT_PATH_UNAVAILABLE"):
        w.start()
    assert w.opens == len(w.writes) == 0 and w.env.CE_MVP_PRODUCT is None


@pytest.mark.skipif(os.name != "nt", reason="PowerShell builder is Windows-only")
@pytest.mark.parametrize("arguments,error", [
    (["-ReleaseVersion", "2.1.0"], "Pass both"),
    (["-SourceCommit", SHA], "Pass both"),
    (["-ReleaseVersion", "2.1.1", "-SourceCommit", SHA], "does not match"),
    (["-ReleaseVersion", "2.1.0", "-SourceCommit", SHA, "-ScoringOnly"], "cannot use -ScoringOnly"),
    (["-ReleaseVersion", "2.1.0", "-SourceCommit", SHA], "new empty output directory"),
])
def test_cpp_release_rejects_before_touching_config(tmp_path, arguments, error):
    config = tmp_path / "cer_id1.json"
    config.write_text('{"target_pid":12345}', encoding="utf-8")
    result = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                             "-File", str(SRC / "Build-CerId1.ps1"), "-CerPath", "missing.exe",
                             "-OutputDirectory", str(tmp_path), *arguments],
                            capture_output=True, text=True)
    assert result.returncode != 0 and error in result.stderr
    assert list(tmp_path.iterdir()) == [config] and config.read_text() == '{"target_pid":12345}'


def test_built_cpp_release_matches_source_and_file_allowlist():
    path = os.environ.get("ID1_RELEASE_ZIP")
    if not path:
        pytest.skip("Set ID1_RELEASE_ZIP to audit a built release ZIP")
    with ZipFile(path) as bundle:
        assert bundle.testzip() is None and set(bundle.namelist()) == CPP_FILES
        receipt = json.loads(bundle.read("build.json"))
        assert receipt["version"] == "2.1.0" and receipt["package_kind"] == "release"
        assert receipt["source_commit"] == os.environ["ID1_RELEASE_SOURCE_COMMIT"]
        config = json.loads(bundle.read("cer_id1.json"))
        assert (config["target_pid"], config["write_value"], config["monitor_interval_ms"],
                config["scan_timeout_ms"], config["scan"]["target_value_float"]) == (0, 1250, 100, 120000, 100)
        assert bundle.read("cer_id1.json") == (SRC / "id1/config.example.json").read_bytes()
        assert receipt["dll_sha256"].lower() == digest(bundle.read("cer_id1.dll"))
        assert receipt["algorithm"] == json.loads(bundle.read("algorithm.json"))
        for entry in receipt["sources"]:
            assert digest((SRC / entry["path"]).read_bytes()) == entry["sha256"].lower()
        for entry in receipt["packaging_sources"]:
            assert digest((ROOT / entry["path"]).read_bytes()) == entry["sha256"].lower()
        for entry in receipt["reference_sources"]:
            assert digest((SRC / entry["path"]).read_bytes()) == entry["sha256"].lower()
        assert {entry["path"] for entry in receipt["files"]} == CPP_FILES - {"build.json"}
        for entry in receipt["files"]:
            assert digest(bundle.read(entry["path"])) == entry["sha256"].lower()
