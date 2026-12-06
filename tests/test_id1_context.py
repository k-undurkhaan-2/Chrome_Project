"""Offline contracts for capture admission, group exclusion and native refinement."""
import json
import os
from pathlib import Path
import struct
import subprocess

import pytest

from id1.offline_study import Words, admit, candidates_from_snapshot

ROOT = Path(__file__).resolve().parents[1]
BASE = [0x10011200, 0x10013800, 0x10042100, 0x10060000, 0x10025600, 0x10028400, 0x10086300]


def test_admission_checks_label_and_real_pool_membership(tmp_path):
    path = tmp_path / "annotation.json"
    annotation = dict(status="labeled", in_initial_pool=True, label="positive",
                      source="operator", ground_truth_address="0x10000")
    (tmp_path / "initial-pool.bin").write_bytes(struct.pack("<Q", 0x10000))
    path.write_text(json.dumps(annotation))
    assert admit(tmp_path)[0][1] == [0x10000]
    for changed, reason in ((dict(status="unlabeled"), "not_labeled"),
                            (dict(in_initial_pool=False), "truth_not_declared_in_pool"),
                            (dict(ground_truth_address="0x20000"), "truth_absent_from_binary_pool")):
        path.write_text(json.dumps(annotation | changed))
        assert admit(tmp_path) == (None, reason)


def test_words_preserve_missing_zero_and_cross_block_boundaries():
    blocks = [({"base": "0x10000"}, b"\x01\x02", b"\x01\x01"),
              ({"base": "0x10002"}, b"\x03\x04\x00\x00\x00\x00\x00", b"\x01" * 6 + b"\x00")]
    words = Words(blocks)
    assert words.word(0x10000) == 0x04030201
    assert words.word(0x10004) == 0
    assert words.word(0x10005) is None
    assert words.word(0xFFFF) is None


def test_absent_region_metadata_is_unknown_instead_of_nonwritable():
    class Snapshot:
        def iter_blocks(self, frame):
            return iter([])
    rows, exclusions = candidates_from_snapshot([0x10000], Snapshot(), {"regions": []}, 0x42C80000)
    assert not rows and exclusions["unknown_region"] == 1 and exclusions["not_writable"] == 0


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


def test_native_context_matches_frozen_coefficients_at_float_boundaries(driver):
    np = pytest.importorskip("numpy")
    from id1.context_study import features
    model = json.loads((ROOT / "reports/2026-12-06/id1-ranking/context-model.json").read_text())
    values = [None, 0, 1, 65535, 65536, 65537, 0xFFFFFFFF,
              0x3F800000, 0x3F800001, 0xBF800000, 0x461C4000, 0x461C4001,
              0x7F800000, 0x7FC00000, 0x80000000]
    for value in values:
        words = [value] * 65
        result = run(driver, dict(candidates=[], contexts=[dict(address=0x10000, words=words)]))
        expected = float(np.dot(features(words[:32] + words[33:]), model["weights"]))
        assert result["context_adjustments"][0]["adjustment"] == pytest.approx(expected, abs=1e-12, rel=0)


def test_held_out_group_labels_cannot_choose_its_model(tmp_path):
    pytest.importorskip("numpy")
    pytest.importorskip("scipy")
    from id1.context_study import evaluate
    for i in range(3):
        rows = [dict(model=0.2, words=[0] * 64), dict(model=0.0, words=[1] * 64)]
        (tmp_path / f"P{i}-context.json").write_text(json.dumps(dict(
            id=f"P{i}", group=f"G{i}", reference=1, rows=rows)))
    first = evaluate(tmp_path, tmp_path / "first.json")
    path = tmp_path / "P0-context.json"
    data = json.loads(path.read_text()); data["reference"] = 0; path.write_text(json.dumps(data))
    second = evaluate(tmp_path, tmp_path / "second.json")
    assert first["nested"][0]["chosen"] == second["nested"][0]["chosen"]
    assert first["nested"][0]["inner_group_accuracy"] == second["nested"][0]["inner_group_accuracy"]
    before = [f for f in first["fits"] if "G0" not in f["training_groups"]]
    after = [f for f in second["fits"] if "G0" not in f["training_groups"]]
    assert before == after
