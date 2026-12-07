"""Deterministic offline statistics and streaming boundary tests."""
from contextlib import ExitStack
import json
import struct

import pytest

from module2_pool_analysis import WindowReader, add_word, aggregate, empty_word_stats, in_pool, main


class Dataset:
    def __init__(self, root):
        self.root = root

    def directory(self, frame):
        assert frame == 0
        return self.root


def blocks(tmp_path, payload, validity, sizes):
    data, mask, descriptions = bytearray(), bytearray(), []
    offset = 0
    for size in sizes:
        descriptions.append(dict(base=f"0x{4096 + offset:016X}", length=size, data_offset=len(data), valid_offset=len(mask)))
        data.extend(payload[offset:offset + size])
        flags = validity[offset:offset + size]
        mask.extend(sum(flags[i + j] << j for j in range(min(8, size - i))) for i in range(0, size, 8))
        offset += size
    assert offset == len(payload)
    (tmp_path / "data.bin").write_bytes(data)
    (tmp_path / "valid.bin").write_bytes(mask)
    (tmp_path / "blocks.jsonl").write_text("".join(json.dumps(row) + "\n" for row in descriptions), encoding="utf-8")
    return Dataset(tmp_path)


def test_typed_statistics_exclude_missing_bytes_and_count_nonfinite():
    stats = empty_word_stats()
    for value in (0, 3, 0xffffffff, 0x3f800000):
        add_word(stats, struct.pack("<I", value), b"\1" * 4)
    add_word(stats, b"\0" * 4, b"\1\0\1\1")
    assert stats == dict(observations=5, valid=4, invalid=1, zero=1, integer_3=1,
                         u32_min=0, u32_max=0xffffffff, i32_min=-1, i32_max=0x3f800000,
                         f32_finite=3, f32_nonfinite=1, f32_min=0.0, f32_max=1.0)


@pytest.mark.parametrize("sizes", [[31], [1, 2, 3, 5, 7, 13], [15, 16]])
def test_words_use_candidate_relative_alignment_across_blocks(tmp_path, sizes):
    payload = bytes(range(31))
    validity = bytes(i != 17 for i in range(31))
    dataset = blocks(tmp_path, payload, validity, sizes)
    with ExitStack() as stack:
        reader = WindowReader(dataset, stack)
        counts = dict(requested=0, valid=0)
        # Candidate at +13; window +2 .. +29, containing a partial word at each end.
        words = list(reader.words(4109, 11, 13, counts))
        assert [row[0] for row in words] == [-8, -4, 4, 8, 12]
        assert all(data == payload[13 + offset:17 + offset] and flags == validity[13 + offset:17 + offset]
                   for offset, data, flags in words)
        assert counts == dict(requested=28, valid=27)
        assert reader.scalar(4112) == (payload[16:20], validity[16:20])
        # A later request can overlap or precede the previous one without losing a block.
        assert reader.scalar(4096) == (payload[:4], validity[:4])


def test_large_window_reads_are_bounded(tmp_path):
    payload = bytes(150000)
    dataset = blocks(tmp_path, payload, b"\1" * len(payload), [80000, 70000])
    with ExitStack() as stack:
        chunks = list(WindowReader(dataset, stack).chunks(4096, len(payload)))
    assert all(len(data) <= 65536 for data, _ in chunks)
    assert sum(map(lambda item: len(item[0]), chunks)) == len(payload)


def test_binary_membership_preserves_64_bit_addresses(tmp_path):
    path = tmp_path / "pool.bin"
    values = [1, 0x8000000000000001, 0xfffffffffffffffe]
    path.write_bytes(b"".join(struct.pack("<Q", value) for value in values))
    assert all(in_pool(path, value) for value in values)
    assert not in_pool(path, 0x8000000000000000)
    path.write_bytes(b"")
    assert not in_pool(path, 1)


def test_aggregate_keeps_partial_cases_and_offset_denominators():
    common = dict(candidates=2, completeness=dict(complete=False, discovery_complete=True), annotation=dict(status="unlabeled"),
                  value_changes=dict(unchanged=2, changed=0, unknown=0), scalar_bytes=dict(requested=8, valid=8, invalid=0),
                  window_bytes=dict(requested=16, valid=12, invalid=4), alignment={"4": {"1": 2}, "8": {"1": 2}, "16": {"1": 2}}, regions={})
    first, second = empty_word_stats(), empty_word_stats()
    add_word(first, struct.pack("<I", 3), b"\1" * 4)
    add_word(second, b"\0" * 4, b"\0" * 4)
    result = aggregate([dict(common, neighborhood={"4": first}), dict(common, neighborhood={"4": second, "8": first})])
    assert result["cases"] == 2 and result["candidates"] == 4 and result["complete_cases"] == 0
    assert result["neighborhood"]["4"]["valid"] == 1 and result["neighborhood"]["4"]["invalid"] == 1
    assert result["neighborhood"]["8"]["observations"] == 1
    assert result["window_bytes"] == dict(requested=32, valid=24, invalid=8)


def test_cli_refuses_duplicate_cases_and_output_inside_dataset(tmp_path):
    case = tmp_path / "case"
    case.mkdir()
    for arguments in (["--case", str(case), "--case", str(case), "--out", str(tmp_path / "out")],
                      ["--case", str(case), "--out", str(case / "analysis")]):
        with pytest.raises(SystemExit) as error:
            main(arguments)
        assert error.value.code == 1
    assert list(case.iterdir()) == []
