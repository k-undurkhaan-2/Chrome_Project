"""Native scoring parity against the current Lua ID1 reference, with no target access.

Build with src/Build-CerId1.ps1 -BuildTests and set ID1_SCORE_DRIVER.
"""
import json
import math
import os
from pathlib import Path
import random
import subprocess

import pytest
from lupa.lua53 import LuaRuntime

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ('f08', 'f18', 'f20', 'f58', 'f68', 'f70', 'f78')
COMPONENTS = ('base_score', 'pointer_reward', 'strong_structure_bonus',
              'sparse_anchor_tail_penalty', 'anchored_fragmented_split_penalty',
              'one_sided_anchorless_split_penalty', 'anchorless_partial_split_penalty',
              'isolated_split_penalty', 'code_blob_penalty', 'scalar_block_penalty',
              'text_block_penalty', 'clone_penalty', 'mirrored_penalty')
BASE = (0x10011200, 0x10013800, 0x10042100, 0x10060000, 0x10025600, 0x10028400, 0x10086300)


@pytest.fixture(scope='module')
def driver():
    path = os.environ.get('ID1_SCORE_DRIVER')
    if not path:
        pytest.skip('Build and set ID1_SCORE_DRIVER to the native parity driver')
    assert Path(path).is_file()
    return path


@pytest.fixture(scope='module')
def oracle():
    reference_directory = os.environ.get('ID1_LUA_REFERENCE_DIR')
    folder = Path(reference_directory) if reference_directory else ROOT / 'src'
    if not reference_directory and not (folder / 'mvp0_frozen_choice.lua').is_file():
        pytest.skip('Optional Lua reference is local; set ID1_LUA_REFERENCE_DIR to run parity checks')
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute('print=function() end')
    baseline = lua.execute((folder / 'mvp0_candidate_report.lua').read_text(encoding='utf-8'))
    model = lua.execute((folder / 'mvp0_frozen_choice.lua').read_text(encoding='utf-8'))
    return lua, baseline, model


def reference(oracle, candidates):
    lua, baseline, model = oracle
    rows = []
    for c in candidates:
        candidate = lua.table_from(dict(zip(FIELDS, c['words'])))
        candidate['value_addr'] = c['address']
        candidate['f28'] = c['value']
        rows.append(baseline.score_candidate(candidate, 0x42C80000))
    rank = baseline.rank_candidates(lua.table_from(rows))
    out = {}
    for row in rank['ranked'].values():
        components = [row[k] for k in COMPONENTS]
        words = lua.table_from([row['candidate'][k] for k in FIELDS])
        f = model.features(words, lua.table_from(components))
        score = model.predict(lua.table_from([row['final_score']]), lua.table_from([f]))[1]
        out[row['candidate']['value_addr']] = dict(
            components=components, score=row['final_score'], model=score,
            family=row['clone_family_id'], family_size=row['template_family_size'],
            baseline_rank=row['rank_position'], hard_pass=row['hard_pass'],
            negative_count=len(row['reasons_negative']), features=list(f.values()))
    top = max((v['model'] for v in out.values()), default=-math.inf)
    leaders = {k for k, v in out.items() if top - v['model'] <= 1e-10}
    return out, leaders, baseline.recommend_action(rank)['recommendation']


def compare(driver, oracle, pools):
    requests = []
    for words in pools:
        requests.append({'candidates': [dict(address=0x100000 + i * 0x100, words=list(w),
                                            value=0x42C80000 if i % 17 else 0)
                                        for i, w in enumerate(words)]})
    run = subprocess.run([driver], input=''.join(json.dumps(r) + '\n' for r in requests),
                         text=True, capture_output=True, timeout=120)
    assert run.returncode == 0, run.stderr
    outputs = [json.loads(line) for line in run.stdout.splitlines()]
    assert len(outputs) == len(requests)
    for request, actual in zip(requests, outputs):
        expected, leaders, recommendation = reference(oracle, request['candidates'])
        assert len(actual['rows']) == len(expected)
        for row in actual['rows']:
            wanted = expected[row['address']]
            for key in ('components', 'score', 'family', 'family_size', 'hard_pass', 'negative_count', 'baseline_rank'):
                assert row[key] == wanted[key], (key, row['address'], request, row, wanted)
            assert row['features'] == pytest.approx(wanted['features'], rel=0, abs=1e-12)
            assert row['model'] == pytest.approx(wanted['model'], rel=0, abs=1e-12)
        assert set(actual['leaders']) == leaders
        assert actual['recommendation'] == recommendation


def test_missingness_boundaries_and_clone_cohorts(driver, oracle):
    cases = [tuple(None if mask & (1 << i) else BASE[i] for i in range(7)) for mask in range(128)]
    cases += [(v,) * 7 for v in (0, 1, 3, 4, 8, 0xFFFF, 0x10000, 0xFFFFFFFF,
                                0x3F800000, 0xBF800000, 0x42C80000, 0x00410042, 0x41424344)]
    compare(driver, oracle, [[], cases, cases * 6, [BASE], [BASE] * 2, [BASE] * 4, [BASE] * 6])


@pytest.mark.parametrize('seed', range(12))
def test_randomized_full_cohort_parity(driver, oracle, seed):
    rng = random.Random(20261205 + seed)
    pools = []
    for _ in range(12):
        words = []
        for _ in range(48):
            page = rng.randrange(0x10000, 0xFFFFFFFF) & ~0xFFFF
            words.append(tuple(rng.choice((None, 0, 1, 3, 8, 0x3F800000, 0xBF800000,
                0x42C80000, 0x41424344, BASE[i], page + rng.randrange(0, 0x10000, 4),
                page + rng.randrange(0, 0x400, 4), rng.randrange(2**32))) for i in range(7)))
        pools.append(words)
    compare(driver, oracle, pools)


def test_complete_pool_exceeds_old_budgets(driver, oracle):
    compare(driver, oracle, [[BASE] * 2101])
