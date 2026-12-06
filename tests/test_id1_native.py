"""Opt-in real CER v0.6.x isolated tests on fresh, owned x64 targets only."""
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import time
from contextlib import contextmanager

import pytest

ROOT = Path(__file__).resolve().parents[1]
CER = Path(os.environ.get('CER_EXE', r'D:\Projects\cheat-engine-in-rust\target\dist\cer\cer.exe'))
pytestmark = pytest.mark.skipif(sys.platform != 'win32' or os.environ.get('ID1_NATIVE_TESTS') != '1',
                                reason='Opt-in owned Windows x64 target integration')


def wait_for(predicate, seconds=30):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(.02)
    raise AssertionError('Timed out waiting for native ID1 state')


def signal_stop(pid):
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.OpenEventW.restype = wintypes.HANDLE
    kernel.SetEvent.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    event = kernel.OpenEventW(2, False, f'Local\\CER_ID1_stop_{pid}')
    if event:
        try:
            assert kernel.SetEvent(event)
        finally:
            kernel.CloseHandle(event)


class Fixture:
    def __init__(self, target, info, folder):
        self.target, self.info, self.folder = target, info, folder
        self.processes = []
        self.status_path = folder / f"cer_id1.{info['pid']}.status.json"

    def command(self, action, **kw):
        self.target.stdin.write(json.dumps(dict(action=action, **kw)) + '\n')
        self.target.stdin.flush()
        return json.loads(self.target.stdout.readline())

    def status(self):
        try:
            return json.loads(self.status_path.read_text(encoding='utf-8'))
        except (FileNotFoundError, PermissionError):
            return {}

    def configure(self, **overrides):
        config = dict(target_pid=self.info['pid'], write_enabled=True, write_value=1250,
                      monitor_interval_ms=30, scan_timeout_ms=120000,
                      scan=dict(target_value_float=100, start_address=self.info['start'],
                                stop_address=self.info['stop']))
        config.update(overrides)
        (self.folder / 'cer_id1.json').write_text(json.dumps(config), encoding='utf-8')

    def start(self, **overrides):
        self.configure(**overrides)
        p = subprocess.Popen([str(CER), '--pid', str(self.info['pid']), 'dll', 'run',
                              str(self.folder / 'cer_id1.dll'), '--mode', 'isolated', '--timeout-ms', '60000'],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8',
                             errors='replace', creationflags=subprocess.CREATE_NO_WINDOW)
        self.processes.append(p)
        return p

    def monitoring(self):
        def ready():
            state = self.status()
            if self.processes[-1].poll() is not None:
                out, err = self.processes[-1].communicate()
                raise AssertionError((self.processes[-1].returncode, out, err, self.target.poll(), state))
            if state.get('state') == 'ERROR':
                raise AssertionError(state)
            return state if state.get('state') == 'MONITORING' else None
        return wait_for(ready)

    def finish(self, process, code=0):
        out, err = process.communicate(timeout=30)
        assert process.returncode == code, (out, err, self.status())
        return out, err


@contextmanager
def fixture(tmp_path, count=1, duplicate=False, choice=False, context=False):
    dll = Path(os.environ['ID1_DLL'])
    tmp_path.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(dll, tmp_path / 'cer_id1.dll')
    p = subprocess.Popen([sys.executable, str(ROOT / 'tests/fixtures/id1_native_target.py'),
                          str(count), 'duplicate' if duplicate else 'choice' if choice else 'context' if context else 'unique'],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, encoding='utf-8', creationflags=subprocess.CREATE_NO_WINDOW)
    f = None
    try:
        info = json.loads(p.stdout.readline())
        f = Fixture(p, info, tmp_path)
        yield f
    finally:
        if f:
            signal_stop(f.info['pid'])
            for run in f.processes:
                try:
                    run.communicate(timeout=15)
                except subprocess.TimeoutExpired:
                    # Reap only the process created by this fixture; never a user application.
                    p.kill()
                    run.communicate(timeout=15)
        if p.poll() is None:
            p.communicate(json.dumps({'action': 'exit'}) + '\n', timeout=10)


def test_isolated_write_rewrite_stop_restart_and_cached_status(tmp_path):
    with fixture(tmp_path / '外部加载 package with spaces') as f:
        p = f.start()
        state = f.monitoring()
        assert state['host_pid'] not in (f.info['pid'], p.pid)
        assert f.command('status')['modules'] == {'cer_id1.dll': False, 'cer_injected_host.dll': False}
        assert state['address'] == f.info['address']
        assert state['raw_count'] == state['scored_count'] == state['model_scored_count'] == 1
        assert state['write_count'] == 1
        f.command('set', value=20)
        wait_for(lambda: f.status().get('rewrite_count') == 1)
        assert f.command('status')['bits'] == struct.unpack('<I', struct.pack('<f', 1250))[0]
        f.command('set', value=1400)
        time.sleep(.15)
        assert f.command('status')['bits'] == struct.unpack('<I', struct.pack('<f', 1400))[0]
        assert f.status()['rewrite_count'] == 1
        signal_stop(f.info['pid'])
        f.finish(p)
        assert f.status()['state'] == 'STOPPED'
        f.command('set', value=10)
        time.sleep(.12)
        assert f.command('status')['bits'] == struct.unpack('<I', struct.pack('<f', 10))[0]
        f.command('set', value=100)
        p = f.start(write_value=777, monitor_interval_ms=20)
        wait_for(lambda: f.status().get('write_value') == 777)
        f.monitoring()
        assert f.command('status')['bits'] == struct.unpack('<I', struct.pack('<f', 777))[0]
        signal_stop(f.info['pid'])
        f.finish(p)


@pytest.mark.parametrize('fault,reason', [('nan', 'VALUE_UNREADABLE_OR_NONFINITE'),
    ('noaccess', 'VALUE_UNREADABLE_OR_NONFINITE'), ('readonly', 'WRITE_FAILED_OR_SHORT')])
def test_monitoring_fault_stops_without_retry(tmp_path, fault, reason):
    with fixture(tmp_path) as f:
        p = f.start(monitor_interval_ms=200)
        f.monitoring()
        if fault == 'readonly':
            # Set below target and change protection in one target command boundary.
            f.command('set', value=20)
        f.command(fault)
        wait_for(lambda: f.status().get('state') == 'ERROR')
        assert f.status()['stop_reason'] == reason
        f.finish(p, code=1)
        writes = f.status()['write_attempts']
        f.command('writable')
        f.command('set', value=12)
        time.sleep(.15)
        assert f.status()['write_attempts'] == writes


def test_ambiguous_and_empty_do_not_write(tmp_path):
    for count in (0, 2):
        with fixture(tmp_path / str(count), count=count, duplicate=True) as f:
            p = f.start()
            f.finish(p, code=1)
            state = f.status()
            assert state['write_attempts'] == 0
            assert state['stop_reason'] == ('NO_CANDIDATE' if count == 0 else 'AMBIGUOUS_MODEL_RANKING')


def test_context_refinement_uses_full_block_reads(tmp_path):
    with fixture(tmp_path, count=2, context=True) as f:
        p = f.start()
        state = f.monitoring()
        assert state['address'] == f.info['address']
        assert state['context_candidate_count'] == 2
        assert state['ranking_model'] == 'frozen_choice_context_v1'
        assert state['version'] == '2.1.0'
        assert state['readback_verified'] is True
        signal_stop(f.info['pid'])
        f.finish(p)


def test_full_pool_and_duplicate_start(tmp_path):
    with fixture(tmp_path, count=9001, choice=True) as f:
        p = f.start()
        state = f.monitoring()
        assert state['raw_count'] == state['inspected_count'] == state['scored_count'] == 9001
        assert state['address'] == f.info['address']
        assert state['baseline_rank'] > 1  # The frozen model actually changes the winner.
        other = f.start()
        out, err = f.finish(other, code=1)
        assert 'ALREADY_RUNNING' in out + err
        assert f.status()['state'] == 'MONITORING'
        signal_stop(f.info['pid'])
        f.finish(p)


@pytest.mark.parametrize('overrides', [dict(write_enabled=False), dict(write_value=1e100),
    dict(monitor_interval_ms=0), dict(scan_timeout_ms=0), dict(target_pid=1)])
def test_invalid_config_never_writes(tmp_path, overrides):
    with fixture(tmp_path) as f:
        p = f.start(**overrides)
        f.finish(p, code=1)
        assert f.command('status')['bits'] == 0x42C80000


def test_scan_deadline_never_writes(tmp_path):
    with fixture(tmp_path, count=2101) as f:
        p = f.start(scan_timeout_ms=1)
        f.finish(p, code=1)
        assert f.status()['write_attempts'] == 0
        assert f.status()['stop_reason'] == 'SCAN_TIMEOUT'


def test_packaged_launcher_start_status_stop(tmp_path):
    with fixture(tmp_path / '启动 package') as f:
        f.configure()
        # Use the actual packaged launcher, rather than a test substitute.
        launcher = Path(os.environ['ID1_DLL']).parent / 'Invoke-CerId1.ps1'
        shell = shutil.which('pwsh') or shutil.which('powershell')
        args = [shell, '-NoProfile', '-File', str(launcher), '-TargetProcessId', str(f.info['pid']),
                '-DllPath', str(f.folder / 'cer_id1.dll'), '-CerPath', str(CER)]
        p = subprocess.Popen([*args, '-Action', 'Start'], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace',
                             creationflags=subprocess.CREATE_NO_WINDOW)
        f.processes.append(p)
        state = f.monitoring()
        assert state['host_pid'] not in (f.info['pid'], p.pid)
        result = subprocess.run([*args, '-Action', 'Status'], capture_output=True, text=True,
                                encoding='utf-8', errors='replace', timeout=15)
        assert result.returncode == 0, result.stderr
        status = json.loads(result.stdout)
        assert status['session_active'] and status['running']
        assert status['version'] == '2.1.0'
        assert status['ranking_model'] == 'frozen_choice_context_v1'
        assert f.command('status')['modules'] == {'cer_id1.dll': False, 'cer_injected_host.dll': False}
        result = subprocess.run([*args, '-Action', 'Stop'], capture_output=True, text=True,
                                encoding='utf-8', errors='replace', timeout=40)
        assert result.returncode == 0, result.stderr
        f.finish(p)
        f.command('set', value=10)
        time.sleep(.15)
        assert f.command('status')['bits'] == struct.unpack('<I', struct.pack('<f', 10))[0]
        result = subprocess.run([*args, '-Action', 'Status'], capture_output=True, text=True,
                                encoding='utf-8', errors='replace', timeout=15)
        assert result.returncode == 0, result.stderr
        status = json.loads(result.stdout)
        assert not status['session_active'] and not status['running']


def test_cli_native_stop_and_target_exit(tmp_path):
    with fixture(tmp_path / 'repl') as f:
        f.configure()
        p = subprocess.Popen([str(CER), '--pid', str(f.info['pid']), '--json'],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, encoding='utf-8', errors='replace', creationflags=subprocess.CREATE_NO_WINDOW)
        f.processes.append(p)
        dll = (f.folder / 'cer_id1.dll').as_posix()
        p.stdin.write(f'dll run "{dll}" --mode isolated --timeout-ms 60000 --background\n')
        p.stdin.flush()
        f.monitoring()
        out, err = p.communicate('stop\nwait\nquit\n', timeout=30)
        assert p.returncode == 0, (out, err)
        launcher = Path(os.environ['ID1_DLL']).parent / 'Invoke-CerId1.ps1'
        shell = shutil.which('pwsh') or shutil.which('powershell')
        result = subprocess.run([shell, '-NoProfile', '-File', str(launcher), '-Action', 'Status',
                                 '-TargetProcessId', str(f.info['pid']), '-DllPath', str(f.folder / 'cer_id1.dll')],
                                capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=15)
        assert result.returncode == 0, result.stderr
        status = json.loads(result.stdout)
        assert not status['running'] and not status['session_active']
        # Isolated cancellation can reap the host before a final receipt is saved.
        assert status['state'] in ('STOPPED', 'INTERRUPTED')
        f.command('set', value=10)
        time.sleep(.1)
        assert f.command('status')['bits'] == struct.unpack('<I', struct.pack('<f', 10))[0]
    with fixture(tmp_path / 'exit') as f:
        p = f.start()
        f.monitoring()
        f.target.communicate(json.dumps({'action': 'exit'}) + '\n', timeout=10)
        f.finish(p, code=1)
