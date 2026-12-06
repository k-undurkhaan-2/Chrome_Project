"""v2.1.0 Lua 5.3/5.4 parity with the frozen model and current C++ driver."""
import hashlib
from importlib import import_module
import json
import math
import os
from pathlib import Path
import random
import struct
import subprocess

import pytest

from test_ce_mvp_native import native, prepared  # noqa: F401
from test_id1_cpp import BASE

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'src'
OFFSETS = (-32, -16, -8, 48, 64, 72, 80)
VALUES = [None, 0, 1, 42, 65535, 65536, 65537, 0xFFFFFFFF, 0x3F800000,
          0x3F800001, 0xBF800000, 0x461C4000, 0x461C4001, 0x7F800000,
          0x7FC00000, 0x80000000]


@pytest.fixture(params=['lua53', 'lua54'])
def context_model(request):
    lua = import_module('lupa.' + request.param).LuaRuntime(unpack_returned_tuples=True)
    model = lua.execute((SRC / 'mvp0_context_choice.lua').read_text(encoding='utf-8'))
    return lua, model


def expected_adjustment(words):
    model = json.loads((ROOT / 'tests/fixtures/id1_context_model.json').read_text())
    terms = []
    for name, weight in zip(model['feature_names'], model['weights']):
        offset, kind = name.split(':')
        word = words[(128 + int(offset)) // 4]
        value = None if word is None else struct.unpack('<f', struct.pack('<I', word))[0]
        flags = dict(missing=word is None, zero=word == 0, one=word == 1,
                     small_uint=word is not None and 0 < word <= 65535,
                     aligned_uint=word is not None and word > 65535 and word % 4 == 0,
                     unit_float=value is not None and math.isfinite(value) and 0 < value <= 1,
                     moderate_float=value is not None and math.isfinite(value) and 1 < abs(value) <= 10000)
        if flags[kind]:
            terms.append(weight)
    return math.fsum(terms)


@pytest.mark.parametrize('value', VALUES)
def test_lua_context_float_boundaries_match_frozen_model(context_model, value):
    lua, model = context_model
    words = [value] * 65
    actual = model.adjustment(lua.table_from(words))
    assert actual == pytest.approx(expected_adjustment(words), abs=1e-12, rel=0)


def test_all_offset_positions_and_missingness_match_frozen_model(context_model):
    lua, model = context_model
    rng = random.Random(2100)
    for _ in range(64):
        words = [rng.choice(VALUES + [rng.randrange(2**32)]) for _ in range(65)]
        assert model.adjustment(lua.table_from(words)) == pytest.approx(
            expected_adjustment(words), abs=1e-12, rel=0)


def test_provenance_and_center_exclusion(context_model):
    lua, model = context_model
    path = ROOT / 'tests/fixtures/id1_context_model.json'
    metadata = json.loads((SRC / 'id1/algorithm.json').read_text())
    assert hashlib.sha256(path.read_text(encoding='utf-8').encode()).hexdigest() == metadata['source_model_sha256']
    source = (SRC / 'mvp0_context_choice.lua').read_text()
    assert metadata['source_model_sha256'] in source and metadata['source_commit'] in source
    assert model.version == '2.1.0' and model.model == metadata['ranking_model']
    context = lua.table_from([0] * 65)
    original = model.adjustment(context)
    context[33] = 0xFFFFFFFF
    assert model.adjustment(context) == original


def test_band_boundary_includes_tolerance_and_leaves_outsiders(context_model):
    lua, model = context_model
    outcome = lua.eval('''function(model)
      local result={ranked={},leaders={}}
      for i,score in ipairs({10.0,8.0-5e-11,8.0-2e-10,7.0}) do
        result.ranked[i]={model_score=score,final_score=score,baseline_rank=i,
          candidate={value_addr=i*512,f28=0x42C80000}}
      end
      local reads={}
      model.refine(result,function(address)
        reads[#reads+1]=address
        local words={}; for i=1,65 do words[i]=0 end
        words[33]=0x42C80000
        return words
      end)
      return {result=result,reads=reads}
    end''')(model)
    assert list(outcome.reads.values()) == [512, 1024]
    assert outcome.result.context_candidate_count == 2
    assert outcome.result.ranked[3].candidate.value_addr == 1536
    assert outcome.result.ranked[3].context_score is None


@pytest.mark.parametrize('difference,leaders', [(5e-11, 2), (2e-10, 1)])
def test_refined_tie_tolerance_is_unchanged(context_model, difference, leaders):
    lua, model = context_model
    result = lua.eval('''function(model,difference)
      local result={ranked={}}
      for i,score in ipairs({1.0,1.0-difference}) do
        result.ranked[i]={model_score=score,baseline_rank=i,candidate={value_addr=i,f28=0}}
      end
      return model.refine(result,function()
        local words={}; for i=1,65 do words[i]=0 end; return words
      end)
    end''')(model, difference)
    assert len(result.leaders) == leaders
    assert result.status == ('UNIQUE' if leaders == 1 else 'AMBIGUOUS')


@pytest.mark.parametrize('count', [2, 2101])
def test_context_selects_last_member_of_complete_band(native, count):
    _, w = native
    for _ in range(count):
        winner = w.object()
    w.memory[winner + 32] = 0x3F800000
    w.start()
    s = w.until_state('MONITORING')
    assert s.address == winner == w.writes[1].address
    assert s.context_candidate_count == count == len(w.context_reads)
    assert s.model_scored_count == count and s.leader_count == 1
    assert s.context_score > s.model_score and s.score == s.context_score
    assert s.baseline_rank == count
    assert s.version == '2.1.0' and s.ranking_model == 'frozen_choice_context_v1'


def test_sole_band_member_skips_context_and_status_is_cached(native):
    _, w = native
    address = w.object()
    w.start()
    s = w.until_state('MONITORING')
    assert s.address == address and s.context_candidate_count == 0
    assert not len(w.context_reads) and s.context_score is None
    assert s.score == s.model_score
    reads = w.reads
    w.env.CE_MVP_PRODUCT.print_status()
    assert w.reads == reads and not len(w.context_reads)


@pytest.mark.parametrize('fault', ['nil', 'throw', 'short', 'hole', 'bad_byte'])
def test_incomplete_or_failed_context_never_writes(native, fault):
    _, w = native
    w.object(); w.object()
    w.fail.context = fault
    w.start()
    s = w.until_state('ERROR')
    assert 'CONTEXT_READ_FAILED' in s.stop_reason
    assert s.address is None and not s.running and s.cleanup_ok
    assert s.write_attempts == s.write_count == len(w.writes) == 0


def test_center_change_after_first_stage_never_writes(native):
    lua, w = native
    w.object(); changed = w.object()
    w.hook = lua.eval('''function(w,address) return function(event)
      if event=='context' then w.memory[address]=0 end
    end end''')(w, changed)
    w.start()
    s = w.until_state('ERROR')
    assert 'CONTEXT_VALUE_CHANGED' in s.stop_reason and s.address is None
    assert len(w.writes) == 0


@pytest.mark.parametrize('action,reason', [('stop', 'OPERATOR_STOP'), ('timeout', 'SCAN_TIMEOUT'),
                                         ('switch', 'CE_TARGET_CHANGED')])
def test_interrupt_during_context_prevents_partial_write(native, action, reason):
    lua, w = native
    w.object(); w.object()
    w.hook = lua.eval('''function(w,action) return function(event)
      if event~='context' then return end
      if action=='stop' then w.stop()
      elseif action=='timeout' then w.time=w.cfg.scan_timeout_ms
      else w.opened=w.opened+1 end
    end end''')(w, action)
    w.start()
    s = w.until_state('STOPPED' if action == 'stop' else 'ERROR')
    assert reason in s.stop_reason and not s.running and s.cleanup_ok
    assert s.address is None and len(w.writes) == 0
    w.step(20)
    assert len(w.writes) == 0


def test_context_failure_after_success_does_not_reuse_previous_address(native):
    _, w = native
    w.object(); winner = w.object()
    w.memory[winner + 32] = 0x3F800000
    w.start(); w.until_state('MONITORING'); w.stop()
    w.memory[winner] = 0x42C80000
    w.fail.context = 'short'
    w.start()
    s = w.until_state('ERROR')
    assert s.address is None and s.model_score is None and s.context_score is None
    assert s.write_count == s.write_attempts == 0 and len(w.writes) == 1


@pytest.fixture(scope='module')
def cpp_driver():
    path = os.environ.get('ID1_SCORE_DRIVER')
    if not path:
        pytest.skip('Build and set ID1_SCORE_DRIVER for C++/Lua end-to-end parity')
    assert Path(path).is_file()
    return path


@pytest.mark.parametrize('seed', range(8))
def test_lua_runtime_matches_cpp_full_pipeline(native, cpp_driver, seed):
    _, w = native
    rng = random.Random(21000 + seed)
    candidates, windows = [], []
    for i in range(32):
        address = w.object()
        words = list(BASE) if i < 8 else [rng.choice([0, 1, 42, BASE[j], rng.randrange(2**32)]) for j in range(7)]
        for offset in range(-128, 129, 4):
            # Leave no missing context bytes; NaN/Inf neighbor words are valid observations.
            w.memory[address + offset] = rng.choice(VALUES[1:] + [rng.randrange(2**32)])
        for offset, word in zip(OFFSETS, words):
            w.memory[address + offset] = word
        w.memory[address] = 0x42C80000
        candidates.append(dict(address=address, words=words, value=0x42C80000))
        windows.append(dict(address=address, words=[w.memory[address + offset] for offset in range(-128, 129, 4)]))
    request = dict(candidates=candidates, contexts=windows, refine=True)
    run = subprocess.run([cpp_driver], input=json.dumps(request)+'\n', text=True,
                         capture_output=True, timeout=30)
    assert run.returncode == 0, run.stderr
    expected = json.loads(run.stdout)
    w.start()
    s = w.until_state('MONITORING' if len(expected['leaders']) == 1 else 'ERROR')
    assert s.leader_count == len(expected['leaders'])
    assert s.context_candidate_count == expected['context_candidates']
    assert s.scored_count == s.model_scored_count == len(candidates)
    if len(expected['leaders']) != 1:
        assert len(w.writes) == 0 and 'AMBIGUOUS_MODEL_RANKING' in s.stop_reason
        return
    leader = expected['leaders'][0]
    row = next(row for row in expected['rows'] if row['address'] == leader)
    assert s.address == leader == w.writes[1].address
    assert s.model_score == pytest.approx(row['model'], abs=1e-12, rel=0)
    assert s.baseline_rank == row['baseline_rank'] and s.baseline_score == row['score']
    assert s.baseline_recommendation == expected['recommendation']
    if s.context_candidate_count:
        adjustment = next(c['adjustment'] for c in expected['context_adjustments'] if c['address'] == leader)
        assert s.context_score == pytest.approx(row['model'] + adjustment, abs=1e-12, rel=0)
    else:
        assert s.context_score is None
