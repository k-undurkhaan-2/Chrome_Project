"""Standalone CT tests using the frozen Lua model and CE API doubles."""
from importlib import import_module
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from zipfile import ZipFile

import pytest

from prepare_ce_mvp import MODULES, lua_path, package, prepare
from test_frozen_choice_lua import ABS_TOL, FIELDS, reference  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"


def blocks(root, record_id):
    record = next(e for e in root.findall("./CheatEntries/CheatEntry") if e.findtext("ID") == str(record_id))
    return re.findall(r"\{\$lua\}\s*(.*?)\{\$asm\}", record.findtext("AssemblerScript"), re.S)


@pytest.fixture(scope="module")
def prepared(tmp_path_factory):
    return prepare(SRC, tmp_path_factory.mktemp("product") / "ce_mvp.local.CT")


def test_release_package_uses_public_config_and_records_sources(tmp_path):
    repository = tmp_path / "source"
    source = repository / "src"
    source.mkdir(parents=True)
    for name in (*MODULES, "ce_mvp.CT", "ce_mvp_config.example.lua", "prepare_ce_mvp.py"):
        (source / name).write_bytes((SRC / name).read_bytes())
    (source / "ce_mvp_config.local.lua").write_text("private configuration must not ship", encoding="utf-8")
    (repository / "docs").mkdir()
    (repository / "docs/ce_mvp_quickstart.md").write_bytes((ROOT / "docs/ce_mvp_quickstart.md").read_bytes())
    (repository / "LICENSE").write_bytes((ROOT / "LICENSE").read_bytes())
    output = tmp_path / "release"
    archive = package(source, output, "2.0.0-alpha.1", "1" * 40)
    with ZipFile(archive) as bundle:
        assert set(bundle.namelist()) == {"ce_mvp.local.CT", "ce_mvp_config.local.lua",
            "ce_mvp_config.example.lua", "README.md", "LICENSE", "build.json"}
        assert bundle.read("ce_mvp_config.local.lua") == (source / "ce_mvp_config.example.lua").read_bytes()
        receipt = json.loads(bundle.read("build.json"))
        assert receipt["source_commit"] == "1" * 40 and receipt["lua_version"] == "5.3"
        assert receipt["version"] == "2.0.0-alpha.1"
        assert receipt["table_sha256"] == hashlib.sha256(bundle.read("ce_mvp.local.CT")).hexdigest()
        for name, digest in receipt["sources"].items():
            assert hashlib.sha256((repository / name).read_bytes()).hexdigest() == digest


def test_release_package_rejects_nonempty_output(tmp_path):
    config = tmp_path / "ce_mvp_config.local.lua"
    config.write_text("existing configuration", encoding="utf-8")
    with pytest.raises(ValueError, match="RELEASE_OUTPUT_NOT_EMPTY"):
        package(SRC, tmp_path, "2.0.0-alpha.1", "1" * 40)
    assert config.read_text(encoding="utf-8") == "existing configuration"


@pytest.fixture(params=["lua53", "lua54"])
def native(request, prepared):
    lua = import_module("lupa." + request.param).LuaRuntime(unpack_returned_tuples=True)
    w = lua.execute((ROOT / "tests/fixtures/ce_mvp_product_mock.lua").read_text(encoding="utf-8"))()
    root = ET.parse(prepared).getroot()
    w.scripts = lua.table_from({i: lua.table_from(blocks(root, i)) for i in (1, 2)})
    yield lua, w
    if w.env.CE_MVP_PRODUCT:
        w.env.CE_MVP_PRODUCT.stop()


def monitoring(w):
    address = w.object()
    w.start()
    w.until_state("MONITORING")
    return address


def test_ct_inert_and_embedded_sources_identical(native, prepared):
    lua, w = native
    root = ET.parse(prepared).getroot()
    assert root.find("LuaScript") is None
    assert [e.findtext("ID") for e in root.findall("./CheatEntries/CheatEntry")] == ["1", "2", "3"]
    script = blocks(root, 1)[0]
    w.env.syntaxcheck = True
    lua.eval("function(code, env) return assert(load(code, '@syntax', 't', env))() end")(script, w.env)
    assert w.opens == 0 and w.env.CE_MVP_PRODUCT is None
    prefix = script[script.index("local sources="):script.index("assert(config_path")]
    embedded = lua.execute(prefix + "\nreturn sources")
    assert set(embedded) == set(MODULES)
    for name in MODULES:
        assert embedded[name] == (SRC / name).read_text(encoding="utf-8")
    w.env.syntaxcheck = None


def legacy_table(lua, w, tmp_path):
    source = tmp_path / 'src'
    source.mkdir()
    for name in MODULES:
        (source / name).write_bytes((SRC / name).read_bytes())
    entrypoint = source / 'ce_mvp.lua'
    w.env.dofile = lua.eval("function(env) return function(path) return assert(loadfile(path,'t',env))() end end")(w.env)
    code = """if syntaxcheck then return end
      local entrypoint=ENTRYPOINT
      if H3A7_CE_MVP then
        assert(debug.getinfo(H3A7_CE_MVP.start,'S').source=='@'..entrypoint,
          'CE_MVP_DIFFERENT_INSTALLATION_RELOAD_CE')
      end
      local m=dofile(entrypoint)
      local ok,reason=m.start()
      if not ok then error(reason) end
    """.replace('ENTRYPOINT', lua_path(entrypoint.as_posix()))
    w.scripts[1][1] = code
    w.scripts[1][2] = "if H3A7_CE_MVP then H3A7_CE_MVP.stop() end"
    return entrypoint


def test_old_h3_table_replaces_cached_alpha_and_reads_existing_config(native, tmp_path):
    lua, w = native
    path = legacy_table(lua, w, tmp_path)
    w.cfg.write_value = 1250; w.cfg.monitor_interval_ms = 100
    w.env.H3A7_CE_MVP = lua.eval("""function(path)
      return assert(load([[return {
        start=function() error('ALPHA_INPUT_REQUIRED') end,
        status=function() return {state='ERROR',running=false} end,
        stop=function() return true end,
      }]],'@'..path))()
    end""")(path.as_posix())
    first = w.object(); winner = w.object(); w.memory[winner + 0x30] = 0
    w.start(); s = w.until_state('MONITORING')
    assert s.model == 'conditional_choice_linear_ridge_0.1'
    assert s.address == winner != first and s.target_value == 1250 and s.interval_ms == 100
    assert w.config_path == (path.parent / 'ce_mvp_config.local.lua').as_posix()
    w.stop(); assert not w.status().running
    w.memory[winner] = 0x42C80000
    w.cfg.write_value = 500
    w.start(); s = w.until_state('MONITORING')
    assert s.target_value == w.writes[2].value == 500
    w.stop(); w.step(50)
    assert len(w.writes) == 2


@pytest.mark.parametrize('state', [{'running': True}, {'running': False, 'cleanup_ok': False}])
def test_old_h3_table_does_not_replace_active_or_unclean_runtime(native, tmp_path, state):
    lua, w = native
    legacy_table(lua, w, tmp_path)
    existing = lua.eval("function(s) return {status=function() return s end, stop=function() error('DO_NOT_STOP') end} end")(
        lua.table_from(state))
    w.env.CE_MVP_PRODUCT = existing
    with pytest.raises(Exception, match='ALREADY_RUNNING|Restart CE'):
        w.start()
    assert w.opens == len(w.writes) == 0
    w.env.CE_MVP_PRODUCT = None


@pytest.mark.parametrize("pid", [37, 20560, 654321, 0xFFFFFFFF])
def test_numeric_pid_from_config_without_allowlist(native, pid):
    _, w = native
    w.cfg.target_pid = pid
    monitoring(w)
    assert w.opened == w.status().pid == pid and w.opens == 1
    assert w.scans[1].args[4] == "42C80000"
    assert w.scans[1].OnlyOneResult is False and w.scans[1].IsUnique is False


def test_full_pool_over_old_budgets_selects_last_candidate(native):
    _, w = native
    for i in range(2101):
        address = w.object(None, i == 2100)
    w.cfg.scan.scan_budget = 2
    w.cfg.scan.max_candidates = 1
    w.start()
    s = w.until_state("MONITORING")
    assert s.raw_count == s.inspected_count == s.filtered_count == s.scored_count == 2101
    assert s.address == address == w.writes[1].address
    assert w.found.destroyed and w.scans[1].destroyed
    assert w.records[3].Address == f"{address:X}"
    w.records[3].Active = True
    assert w.records[3].Active is False


def test_review_top_rank_written(native):
    _, w = native
    w.object(); changed = w.object()
    w.memory[changed + 0x30] = 0
    w.start(); s = w.until_state("MONITORING")
    assert s.baseline_recommendation == "REVIEW" and len(w.writes) == 1 and s.readback_verified
    assert s.address == changed and s.prediction_status == "UNIQUE"
    assert s.recommendation is None  # Baseline thresholds are not model confidence.


def test_only_original_hard_filter_gates_rank_one(native):
    _, w = native
    w.object(None, False)
    w.start(); s = w.until_state("MONITORING")
    assert s.baseline_recommendation == "REJECT" and len(w.writes) == 1


def baseline_result(lua, w):
    sources = lua.table_from({name: (SRC / name).read_text(encoding="utf-8") for name in MODULES})
    return lua.eval("""function(w, sources)
      local e=w.env
      local scan=e.createMemScan()
      scan.firstScan(0,2,0,'42C80000','',0,0x7FFFFFFFFFFF)
      e.getCurrentMemscan=function() return scan end
      e.getAddress=function(addr) return tonumber(addr,16) end
      assert(load(sources['mvp0_candidate_report.lua'],'@reference','t',e))()
      local collector=assert(load(sources['mvp0_foundlist_collector.lua'],'@reference','t',e))()
      local result=collector.run({scan_budget=#w.addresses,max_candidates=#w.addresses,target_value_float=100,
        target_value_pattern=0x42C80000,filter_target_match=true,use_prescore_selection=true,
        probe_full_foundlist=false,stable_filter_intersection_enabled=false})
      scan.destroy()
      return result.result
    end""")(w, sources)


def test_frozen_model_changes_written_winner_and_matches_python_reference(native, reference):
    lua, w = native
    original = w.object(); changed = w.object(); w.object(None, False)
    w.memory[changed + 0x30] = 0
    baseline = baseline_result(lua, w)
    assert baseline.best.candidate.value_addr == original
    scored = list(baseline.ranked.values())
    rows = [reference.features(tuple(row.candidate[k] for k in FIELDS),
                               tuple(row[k] for k in reference.components)) for row in scored]
    predictions = reference.predict([row.final_score for row in scored], rows, reference.model)
    leaders = reference.leaders(predictions)
    assert len(leaders) == 1
    expected = scored[leaders[0]]
    assert expected.candidate.value_addr == changed
    w.start(); s = w.until_state("MONITORING")
    assert s.address == changed == w.writes[1].address
    assert abs(s.score - predictions[leaders[0]]) <= ABS_TOL
    assert s.baseline_score == expected.final_score
    assert s.baseline_rank == leaders[0] + 1
    assert s.model == "conditional_choice_linear_ridge_0.1"
    assert s.leader_count == 1 and s.model_scored_count == len(scored)
    assert s.algorithm_compute_ms >= 0 and s.scan_and_rank_ms >= s.algorithm_compute_ms


def test_tied_model_leaders_do_not_fall_back_to_baseline_order(native):
    _, w = native
    w.object(); w.object()
    w.start(); s = w.until_state("ERROR")
    assert "AMBIGUOUS_MODEL_RANKING" in s.stop_reason
    assert s.prediction_status == "AMBIGUOUS" and s.leader_count == 2
    assert s.model_scored_count == 2 and s.address is None
    assert not s.running and s.cleanup_ok and len(w.writes) == 0
    w.step(100)
    assert len(w.writes) == 0


@pytest.mark.parametrize("method", ["features", "predict", "leaders"])
def test_model_failure_after_prior_success_never_reuses_previous_selection(native, method):
    lua, w = native
    address = monitoring(w)
    w.stop(); w.memory[address] = 0x42C80000
    w.env.fault_method = method
    lua.execute("""function inject_model_failure(env)
      local original=load
      env.load=function(source,name,mode,scope)
        local chunk,err=original(source,name,mode,scope)
        if name~='@mvp0_frozen_choice.lua' or not chunk then return chunk,err end
        return function()
          local model=chunk()
          model[env.fault_method]=function() error('MODEL_FAILURE') end
          return model
        end
      end
    end""")
    lua.globals().inject_model_failure(w.env)
    w.start(); s = w.until_state("ERROR")
    assert "MODEL_FAILURE" in s.stop_reason and s.address is None
    assert s.model_scored_count == 0 and s.cleanup_ok and s.write_count == 0
    w.step(100)
    assert len(w.writes) == 1


@pytest.mark.parametrize("action", ["stop", "timeout", "target_switch"])
def test_frozen_prediction_checkpoints_stop_without_partial_write(native, action):
    lua, w = native
    w.object()
    w.cfg.scan.collection_batch_size = 1
    lua.execute("""function watch_predictions(env)
      local original=load
      env.load=function(source,name,mode,scope)
        local chunk,err=original(source,name,mode,scope)
        if name~='@mvp0_frozen_choice.lua' or not chunk then return chunk,err end
        return function()
          local model=chunk()
          local predict=model.predict
          model.predict=function(...)
            env.prediction_calls=(env.prediction_calls or 0)+1
            return predict(...)
          end
          return model
        end
      end
    end""")
    lua.globals().watch_predictions(w.env)
    w.start()
    for _ in range(10000):
        w.step()
        if w.env.prediction_calls:
            break
    assert w.env.prediction_calls == 1 and w.status().state == "RANKING"
    if action == "stop":
        w.stop()
    elif action == "timeout":
        w.time = w.cfg.scan_timeout_ms
    else:
        w.opened = 202
    w.step()
    s = w.status()
    assert s.state == ("STOPPED" if action == "stop" else "ERROR")
    assert not s.running and s.cleanup_ok and len(w.writes) == 0
    assert s.address is None and s.model_scored_count == 0


def test_missing_embedded_model_rejects_before_attach(native):
    lua, w = native
    api = lua.eval("function(source, env) return assert(load(source,'@ce_mvp.lua','t',env))() end")(
        (SRC / "ce_mvp.lua").read_text(encoding="utf-8"), w.env)
    sources = lua.table_from({name: (SRC / name).read_text(encoding="utf-8") for name in MODULES
                              if name != "mvp0_frozen_choice.lua"})
    ok, error = api.start("config.lua", sources)
    assert not ok and "Embedded algorithms are missing" in error
    assert w.opens == len(w.writes) == 0


def test_config_period_and_repeated_rewrites(native):
    _, w = native
    w.cfg.monitor_interval_ms = 750
    address = monitoring(w)
    start = w.writes[1].time
    w.memory[address] = 0x42280000
    w.step(14)
    assert len(w.writes) == 1
    w.step()
    assert len(w.writes) == 2 and w.writes[2].time == start + 750
    assert w.memory[address] == 0x42FA0000
    w.memory[address] = 0x42C80000
    w.step(15)
    assert len(w.writes) == 3 and w.status().rewrite_count == 2
    assert len(w.scans) == w.opens == 1


@pytest.mark.parametrize("bits", [0x42FA0000, 0x43160000])
def test_equal_or_above_left_alone(native, bits):
    _, w = native
    address = monitoring(w); w.memory[address] = bits
    w.step(40)
    assert len(w.writes) == 1 and w.memory[address] == bits


@pytest.mark.parametrize("fault", ["nil", "???", "nan", "infinity", "target_switch"])
def test_first_invalid_read_stops_without_later_writes(native, fault):
    _, w = native
    monitoring(w)
    if fault == "nil": w.fail.unreadable = True
    elif fault == "???": w.fail.float = "???"
    elif fault == "nan": w.fail.float = float("nan")
    elif fault == "infinity": w.fail.float = float("inf")
    else: w.opened = 909
    w.until_state("ERROR")
    s = w.status()
    assert not s.running and s.cleanup_ok and w.records[1].Active is False
    assert ("CE_TARGET_CHANGED" if fault == "target_switch" else "VALUE_UNREADABLE") in s.stop_reason
    reads = w.reads
    w.fail.unreadable = False; w.fail.float = None; w.opened = w.cfg.target_pid
    w.step(100)
    assert w.reads == reads and len(w.writes) == 1 and len(w.scans) == 1


@pytest.mark.parametrize("phase", ["scan", "ranking", "monitor"])
def test_unchecking_id1_cancels_each_phase(native, phase):
    _, w = native
    w.object()
    if phase == "scan": w.fail.scan_pending = True
    if phase == "ranking": w.cfg.scan.collection_batch_size = 1
    w.start()
    if phase == "ranking": w.until_state("RANKING")
    if phase == "monitor": w.until_state("MONITORING")
    w.stop(); writes = len(w.writes); reads = w.reads
    w.step(100)
    assert w.status().state == "STOPPED" and w.status().cleanup_ok
    assert len(w.writes) == writes and w.reads == reads
    assert w.scans[1].destroyed and all(t.destroyed for t in w.timers.values())


@pytest.mark.parametrize("fault,reason", [("write", "WRITE_FAILED"), ("readback", "WRITE_READBACK_MISMATCH")])
def test_write_or_readback_failure_stops_without_retry(native, fault, reason):
    _, w = native
    address = monitoring(w); w.memory[address] = 0x42280000
    w.fail[fault] = True
    w.until_state("ERROR"); w.step(100)
    assert reason in w.status().stop_reason and len(w.writes) == 2


def test_reread_config_beside_relocated_table(native):
    _, w = native
    w.filename = "D:/portable product/ce_mvp.local.CT"
    address = monitoring(w)
    assert w.config_path == "D:/portable product/ce_mvp_config.local.lua"
    w.stop(); w.cfg.target_pid = 909; w.cfg.write_value = 150
    w.cfg.monitor_interval_ms = 150
    w.cfg.scan.target_value_float = 63.5; w.cfg.scan.target_value_pattern = 0x427E0000
    w.cfg.scan.start_address = hex(address); w.cfg.scan.stop_address = hex(address + 128)
    w.cfg.scan.collection_batch_size = 1000; w.cfg.scan.collection_slice_ms = 5
    w.cfg.scan_timeout_ms = 7000
    w.memory[address] = 0x427E0000
    w.start(); s = w.until_state("MONITORING")
    assert s.pid == 909 and s.target_value == 150 and w.opens == 2
    assert s.config_path == w.config_path and s.interval_ms == 150
    assert s.search_value == 63.5 and w.scans[2].args[4] == "427E0000"
    assert s.scan_start_address == w.scans[2].args[6] == address
    assert s.scan_stop_address == w.scans[2].args[7] == address + 128
    assert s.collection_batch_size == 1000 and s.collection_slice_ms == 5
    assert s.scan_timeout_ms == 7000
    w.memory[address] = 0x41480000
    w.step(2)
    assert len(w.writes) == 2
    w.step()
    assert len(w.writes) == 3 and w.writes[3].value == 150


def test_prepared_fallback_config_is_beside_output_even_without_save_dialog(native, prepared):
    lua, w = native
    w.env.getMainForm = lua.eval("function() return {} end")
    monitoring(w)
    assert w.config_path == (prepared.parent / "ce_mvp_config.local.lua").as_posix()


def test_config_is_read_from_disk_and_reread_after_edit(native, tmp_path):
    lua, w = native
    cfg = tmp_path / "ce_mvp_config.local.lua"
    w.filename = (tmp_path / "ce_mvp.local.CT").as_posix()
    w.env.loadfile = lua.globals().loadfile
    text = """return {target_pid=%d,write_enabled=true,write_value=%s,monitor_interval_ms=100,
      scan={target_value_float=100},scan_timeout_ms=10000}"""
    cfg.write_text(text % (401, 250), encoding="utf-8")
    address = monitoring(w)
    assert w.status().pid == 401 and w.writes[1].value == 250
    w.stop(); w.memory[address] = 0x42C80000
    cfg.write_text(text % (402, 1250), encoding="utf-8")
    w.start(); s = w.until_state("MONITORING")
    assert s.pid == 402 and s.target_value == w.writes[2].value == 1250
    assert s.config_path == cfg.as_posix() and s.interval_ms == 100
    w.stop(); cfg.unlink()
    with pytest.raises(Exception):
        w.start()
    assert w.opens == 2 and len(w.writes) == 2


@pytest.mark.parametrize("field", ["collection_batch_size", "collection_slice_ms", "scan_timeout_ms"])
def test_false_timing_settings_reject_instead_of_silently_using_defaults(native, field):
    _, w = native
    owner = w.cfg if field == "scan_timeout_ms" else w.cfg.scan
    owner[field] = False
    with pytest.raises(Exception):
        w.start()
    assert w.opens == len(w.writes) == 0


def test_legacy_fields_do_not_select_modes_or_gate_writes(native):
    lua, w = native
    w.cfg.engineering_extensions = lua.table_from({"strict_attachment": True})
    w.cfg.diagnostics = "ignored"
    w.cfg.max_rescan_attempts = "ignored"
    w.cfg.scan.scan_budget = "ignored"
    w.cfg.scan.max_candidates = 0
    w.cfg.input_source = "OWNED_SYNTHETIC"
    monitoring(w)
    assert w.opened == 101 and len(w.writes) == 1


@pytest.mark.parametrize("fault", ["pid", "disabled", "pattern", "interval", "attach", "config"])
def test_invalid_input_or_failed_attach_never_writes(native, fault):
    _, w = native
    if fault == "pid": w.cfg.target_pid = 0
    elif fault == "disabled": w.cfg.write_enabled = False
    elif fault == "pattern": w.cfg.scan.target_value_pattern = 0
    elif fault == "interval": w.cfg.monitor_interval_ms = 0
    else: w.fail[fault] = True
    with pytest.raises(Exception): w.start()
    assert w.status().state == "ERROR" and len(w.writes) == 0 and len(w.scans) == 0


def test_empty_pool_never_writes(native):
    _, w = native
    w.start(); w.until_state("ERROR")
    assert "NO_HARD_PASS_CANDIDATE" in w.status().stop_reason and len(w.writes) == 0


def test_timeout_never_writes_partial_ranking(native):
    _, w = native
    for _ in range(50): w.object()
    w.cfg.scan_timeout_ms = 250; w.cfg.scan.collection_batch_size = 1
    w.start(); w.until_state("ERROR")
    assert "SCAN_TIMEOUT" in w.status().stop_reason and len(w.writes) == 0


def test_builder_handles_paths_and_xml_delimiters(tmp_path):
    lua = import_module("lupa.lua53").LuaRuntime()
    path = "D:/表 ' quoted ]]> folder/config.lua"
    assert lua.eval(lua_path(path)) == path
    source = tmp_path / "source"; source.mkdir()
    (source / "ce_mvp.CT").write_bytes((SRC / "ce_mvp.CT").read_bytes())
    for name in MODULES:
        (source / name).write_text("-- ]]> and ]====] delimiters\nreturn {}\n", encoding="utf-8")
    table = prepare(source)
    script = blocks(ET.parse(table).getroot(), 1)[0]
    prefix = script[script.index("local sources="):script.index("assert(config_path")]
    embedded = lua.execute(prefix + "\nreturn sources")
    for name in MODULES:
        assert embedded[name] == (source / name).read_text(encoding="utf-8")


def test_search_and_write_values_are_not_fixed_to_test_examples(native):
    _, w = native
    address = w.object()
    w.memory[address] = 0x427E0000  # 63.5
    w.cfg.scan.target_value_float = 63.5
    w.cfg.scan.target_value_pattern = 0x427E0000
    w.cfg.write_value = 42.25
    w.start(); s = w.until_state("MONITORING")
    assert w.scans[1].args[4] == "427E0000"
    assert s.current_value == 42.25 and w.memory[address] == 0x42290000
    w.memory[address] = 0x41480000  # 12.5
    w.step(20)
    assert w.memory[address] == 0x42290000 and len(w.writes) == 2


@pytest.mark.parametrize("lo,hi", [("bad", "bad"), ("0x10000", None), (20, 10), (False, False)])
def test_invalid_bounds_do_not_silently_become_process_scope(native, lo, hi):
    _, w = native
    w.cfg.scan.start_address = lo; w.cfg.scan.stop_address = hi
    with pytest.raises(Exception): w.start()
    assert w.opens == 0 and len(w.writes) == 0


def test_cleanup_failure_blocks_write_and_restart(native):
    _, w = native
    w.object(); w.fail.scan_destroy = True
    w.start(); w.until_state("ERROR")
    assert w.status().cleanup_ok is False and len(w.writes) == 0
    with pytest.raises(Exception, match="Restart CE after cleanup failure"):
        w.start()
