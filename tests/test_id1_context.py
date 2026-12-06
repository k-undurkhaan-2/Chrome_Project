"""Frozen experimental context model parity and v2.1.0 selection contracts."""
import hashlib
import json
import math
import os
import random
from pathlib import Path
import struct
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASE = [0x10011200, 0x10013800, 0x10042100, 0x10060000, 0x10025600, 0x10028400, 0x10086300]


@pytest.fixture(scope="module")
def driver():
    path = os.environ.get("ID1_SCORE_DRIVER")
    if not path:
        pytest.skip("Build and set ID1_SCORE_DRIVER")
    assert Path(path).is_file()
    return path


def run(driver, request, success=True):
    result = subprocess.run([driver], input=json.dumps(request) + "\n", text=True,
                            capture_output=True, timeout=30)
    if not success:
        assert result.returncode != 0 and not result.stdout
        return result.stderr
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def candidates():
    return [dict(address=a, words=BASE, value=0x42C80000) for a in (0x100028, 0x200028)]


def contexts():
    result = []
    for row in candidates():
        words = [0] * 65
        words[32] = row["value"]
        for off, value in zip((-32, -16, -8, 48, 64, 72, 80), BASE):
            words[(128 + off) // 4] = value
        result.append(dict(address=row["address"], words=words))
    return result


def test_refinement_distinguishes_context_without_address_tie_break(driver):
    request = dict(candidates=candidates(), contexts=contexts(), refine=True)
    tied = run(driver, request)
    assert len(tied["leaders"]) == 2
    request["contexts"][1]["words"][40] = 0x3F800000  # offset +32, unit Float32
    expected = request["candidates"][1]["address"]
    result = run(driver, request)
    assert result["leaders"] == [expected] and result["context_candidates"] == 2
    request["candidates"].reverse()
    request["contexts"].reverse()
    assert run(driver, request)["leaders"] == [expected]


def test_single_band_member_needs_no_context(driver):
    request = dict(candidates=[candidates()[0]], refine=True)
    result = run(driver, request)
    assert result["context_candidates"] == 0
    assert result["leaders"] == [request["candidates"][0]["address"]]


@pytest.mark.parametrize("index,value,reason", [(0, None, "INCOMPLETE_CONTEXT"),
                                                (32, 0, "CONTEXT_VALUE_CHANGED")])
def test_context_failure_has_no_successful_ranking(driver, index, value, reason):
    request = dict(candidates=candidates(), contexts=contexts(), refine=True)
    request["contexts"][0]["words"][index] = value
    assert reason in run(driver, request, success=False)


@pytest.mark.parametrize("value", [None, 0, 1, 65535, 65536, 65537, 0xFFFFFFFF,
    0x3F800000, 0x3F800001, 0xBF800000, 0x461C4000, 0x461C4001,
    0x7F800000, 0x7FC00000, 0x80000000])
def test_native_context_matches_frozen_coefficients_at_float_boundaries(driver, value):
    model = json.loads((ROOT / "tests/fixtures/id1_context_model.json").read_text())
    words = [value] * 65
    result = run(driver, dict(candidates=[], contexts=[dict(address=0x10000, words=words)]))
    f = None if value is None else struct.unpack("<f", struct.pack("<I", value))[0]
    flags = (value is None, value == 0, value == 1,
             value is not None and 0 < value <= 65535,
             value is not None and value > 65535 and value % 4 == 0,
             f is not None and math.isfinite(f) and 0 < f <= 1,
             f is not None and math.isfinite(f) and 1 < abs(f) <= 10000)
    expected = math.fsum(w for i, w in enumerate(model["weights"]) if flags[i % 7])
    assert result["context_adjustments"][0]["adjustment"] == pytest.approx(expected, abs=1e-12, rel=0)


def test_frozen_model_provenance_and_center_exclusion(driver):
    model_path = ROOT / "tests/fixtures/id1_context_model.json"
    metadata = json.loads((ROOT / "src/id1/algorithm.json").read_text())
    assert hashlib.sha256(model_path.read_text(encoding='utf-8').encode('utf-8')).hexdigest() == metadata["source_model_sha256"]
    assert metadata["source_commit"] == "b96abe351a44b908041d3baa777093684cf02fef"
    model = json.loads(model_path.read_text())
    assert len(model["weights"]) == 448 and model["frozen_band"] == 2.0
    assert all(not name.startswith("0:") for name in model["feature_names"])
    window = contexts()[0]
    result = run(driver, dict(candidates=[], contexts=[window]))
    window["words"][32] = 0xFFFFFFFF
    changed = run(driver, dict(candidates=[], contexts=[window]))
    assert result["context_adjustments"] == changed["context_adjustments"]


def test_refinement_reads_every_ambiguous_member_above_old_caps(driver):
    rows, windows = [], []
    for i in range(2101):
        address = 0x100000 + i * 0x200
        rows.append(dict(address=address, words=BASE, value=0x42C80000))
        context = contexts()[0]
        context["address"] = address
        windows.append(context)
    windows[-1]["words"][40] = 0x3F800000
    result = run(driver, dict(candidates=rows, contexts=windows, refine=True, details=False))
    assert result["context_candidates"] == 2101
    assert result["leaders"] == [rows[-1]["address"]]


def test_candidates_outside_band_do_not_require_context(driver):
    rows = candidates() + [dict(address=0x300028, words=[0] * 7, value=0x42C80000)]
    first = run(driver, dict(candidates=rows))
    assert first["rows"][0]["model"] - first["rows"][-1]["model"] > 2.0
    result = run(driver, dict(candidates=rows, contexts=contexts(), refine=True))
    assert result["context_candidates"] == 2
    assert result["rows"][-1]["address"] == 0x300028


def test_context_coefficients_keep_their_offset_positions(driver):
    model = json.loads((ROOT / "tests/fixtures/id1_context_model.json").read_text())
    rng = random.Random(2100)
    values = [None, 0, 1, 42, 65535, 65536, 65537, 0x3F800000,
              0x40000000, 0xBF800000, 0x7F800000, 0x7FC00000]
    windows = [dict(address=0x10000 + i * 0x200,
                    words=[rng.choice(values + [rng.randrange(2**32)]) for _ in range(65)])
               for i in range(64)]
    result = run(driver, dict(candidates=[], contexts=windows))
    for window, actual in zip(windows, result["context_adjustments"]):
        terms = []
        for offset, weight in zip(model["feature_names"], model["weights"]):
            byte_offset, kind = offset.split(":")
            word = window["words"][(128 + int(byte_offset)) // 4]
            value = None if word is None else struct.unpack("<f", struct.pack("<I", word))[0]
            flags = dict(missing=word is None, zero=word == 0, one=word == 1,
                         small_uint=word is not None and 0 < word <= 65535,
                         aligned_uint=word is not None and word > 65535 and word % 4 == 0,
                         unit_float=value is not None and math.isfinite(value) and 0 < value <= 1,
                         moderate_float=value is not None and math.isfinite(value) and 1 < abs(value) <= 10000)
            if flags[kind]:
                terms.append(weight)
        assert actual["address"] == window["address"]
        assert actual["adjustment"] == pytest.approx(math.fsum(terms), abs=1e-12, rel=0)
