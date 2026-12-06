"""ABI fault injection into a native test host with no target-memory access."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest


@pytest.mark.parametrize('scenario,reason,writes,code', [
    ('incomplete', 'INCOMPLETE_SCAN', 0, 1),
    ('page_short', 'INCOMPLETE_ADDRESS_POOL', 0, 1),
    ('read_short', 'NO_CANDIDATE', 0, 1),
    ('hard_filter', 'MODEL_LEADER_HARD_FILTER_FAILED', 0, 1),
    ('write_short', 'WRITE_FAILED_OR_SHORT', 1, 1),
    ('readback', 'WRITE_READBACK_MISMATCH', 1, 1),
    ('stop_filter', 'STOP_REQUESTED', 0, 0),
    ('stop_before_write', 'STOP_REQUESTED', 0, 0),
    ('close_failed', 'CER operation failed', 0, 1),
    ('recovered', 'STOP_REQUESTED', 1, 0),
    ('context_short', 'CONTEXT_READ_FAILED', 0, 1),
    ('context_changed', 'CONTEXT_VALUE_CHANGED', 0, 1),
    ('context_stop', 'STOP_REQUESTED', 0, 0),
    ('context_tie', 'AMBIGUOUS_MODEL_RANKING', 0, 1),
    ('context_success', 'STOP_REQUESTED', 1, 0),
])
def test_native_abi_faults(tmp_path, scenario, reason, writes, code):
    source = os.environ.get('ID1_RUNTIME_DRIVER')
    if not source:
        pytest.skip('Build with -BuildTests and set ID1_RUNTIME_DRIVER')
    exe = tmp_path / 'id1_runtime_driver.exe'
    shutil.copyfile(Path(source), exe)
    result = subprocess.run([str(exe), scenario], text=True, capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr
    status = json.loads(result.stdout)
    assert status['stop_reason'].startswith(reason), status
    assert status['host_writes'] == writes
    assert status['return_code'] == code
    assert status['host_closes'] >= 1
    assert status['running'] is False
    if scenario == 'recovered':
        assert status['rewrite_count'] == 0
        assert status['write_count'] == 1
    if scenario == 'context_success':
        assert status['written_address'] == 0x200028
        assert status['context_reads'] == status['context_candidate_count'] == 2
        assert status['readback_verified'] is True
