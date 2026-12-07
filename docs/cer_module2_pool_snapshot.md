# Module2 integer initial-pool capture and analysis

Module2 searches exact **u32 = 3**, the four bytes `03 00 00 00`. It is an
independent research collector, unrelated to the Cheat Table's ID2 status entry.
Every discovered address is retained. There is no ranking, candidate cap,
automatic rescan, model training, or target-memory write.

## Build and run

The validated baseline is Windows x64 and CER 0.6.2 with ABI V3,
`regions-query`, and `cer-script-host.exe` beside `cer.exe`. Building requires
MSVC x64; running a prebuilt package requires only CER and PowerShell 5.1+.
Python 3.11+ is needed only for offline analysis.

```powershell
& 'D:\armedforces.io-v2\src\Build-CerModule2PoolSnapshot.ps1'
```

The build defaults to `reports/YYYY-MM-DD/cer-module2-pool-dll/` and produces
`cer_module2_pool_snapshot.dll`, its ZIP package and a hash-bearing `build.json`.
The package contains the launcher, example configuration, analysis script,
this guide, project license and JSON parser license. Capture needs no compiler
or Python installation. Keep both licenses when distributing the package.

The standard release uses manual configuration, matching the first module's
pool collector. Start it with the intended DLL and no preset configuration:

```powershell
& 'D:\armedforces.io-v2\src\Invoke-CerModule2PoolSnapshot.ps1' `
    -DllPath 'D:\armedforces.io-v2\reports\2026-12-07\cer-module2-pool-dll\cer_module2_pool_snapshot.dll'
```

Use your actual build date/path. From an extracted release package, run
`.\Invoke-CerModule2PoolSnapshot.ps1`; it finds the DLL beside the launcher.
The launcher asks for PID, before/after window size, alignment, scan bounds and
a new output directory. Enter accepts a shown default. It asks for the optional
ground-truth address (`true_addr`) only after capture and verification finish.
No adjacent configuration file is loaded automatically. The bundled example
configuration does not bypass any prompts in this standard startup flow.

For an explicitly configured run, copy and edit
`module2_pool_config.example.json`, then opt in with `-ConfigPath`:

```powershell
.\Invoke-CerModule2PoolSnapshot.ps1 -ConfigPath .\my-module2.json `
    -TargetProcessId 1234 -CerPath 'C:\Tools\cer\cer.exe'
```

Replace 1234 with the intended current PID. Explicit `-TargetProcessId`,
`-CerPath`, `-DllPath`, `-OutputDirectory` and `-TimeoutMinutes` override the
corresponding configuration fields. A complete configuration suppresses capture
configuration prompts; PID 0 still requests a PID. The ground-truth prompt is
always deferred until the host has exited successfully.

Machine-specific quick launchers and fixed local profiles belong under
`reports/`. They are separate local assets and are not included in the standard
release ZIP or automatically selected by the standard launcher.

| Configuration field | Default |
| --- | --- |
| `schema` | `cer-module2-pool-config/v1` |
| `target_pid` | 0, ask before capture |
| `value_type`, `value` | `u32`, 3; other queries are rejected |
| `before`, `after` | 256 bytes each |
| `alignment` | 1, includes unaligned matches |
| `start`, `end` | `0x0000000000000000`, `0xFFFFFFFFFFFFFFFF`; end exclusive |
| `timeout_minutes` | 120, applies to the native capture/verification invocation |
| `cer_path` | `D:\Projects\cheat-engine-in-rust\target\dist\cer\cer.exe` |
| `dll_path` | DLL beside the launcher, otherwise today's repository build |
| `output_directory` | Unique `reports/YYYY-MM-DD/module2-pool-.../` |

Addresses are hexadecimal strings; counts are unsigned decimal integers or
`0x` strings. Paths in the config resolve against the launcher's working
directory. Normalized absolute paths are saved in each request. Existing case
directories are rejected, including empty directories. Configuration EOF,
invalid parameters and arithmetic overflow fail explicitly.

## Isolated execution and saved evidence

The launcher records the PID's creation time and the CER/DLL hashes in a unique
`request.json`. It passes the absolute request path through the child-process
environment variable `CER_MODULE2_POOL_REQUEST` and restores the previous value
after execution. CER loads the DLL in its external `cer-script-host.exe` using
`--mode isolated`; the DLL never reads stdin. There is no inproc or injection
fallback. The scan identity must match the request.

One exact scan covers all readable regions, without writable, executable,
module or memory-kind filtering. The same native scan handle supplies one fixed
`candidate-windows` frame. The default window is `[address-256,address+260)`.
The scanner and window reads occur at different times; this is not an atomic
snapshot. An address stays in the pool if its value changes after discovery.

The dataset retains the existing `cer-initial-pool/v3` layout:

- `initial-pool.bin`: every address, sorted, as headerless little-endian u64;
  exactly eight bytes per candidate.
- `windows.cersnap/`: V3 snapshot directory with selection, original u32 scan
  values, raw window bytes, byte-validity masks, native region observations and
  observation times. Overlapping windows share stored blocks.
- `capture.json`, `scan.json`, `snapshot-request.json`, `region-capability.json`:
  collection parameters, identity, provenance, counts and validation receipts.
- `value-observations.jsonl`: original and captured raw scalar bytes, validity,
  timing and `changed` / `unchanged` / `unknown` for every candidate.
- `annotation.json`: the separate optional positive label, using candidate keys
  `address:<16-digit-uppercase-hex>:04`.
- `operation.json`: execution/annotation status. `snapshot-verification.log`
  records the explicitly configured `cer.exe` offline verifier's output.

`discovery_complete`, `capture_complete` and `region_metadata_complete` are
independent. Their conjunction is `complete`; complete-pool evaluation
eligibility describes discovery coverage only. Respect `win32.valid_fields`
before consuming raw region properties. Invalid payload bytes are placeholders,
not observed zeroes. Partial reads, zero matches and missing labels can finish
successfully. Corruption, inconsistent identity/counts, save failure or resource
limits fail explicitly without truncating the pool. Already-published files are
retained. CER's frame metadata limit remains 16 MiB.

Ctrl+C or the native deadline can terminate the companion host. The launcher
records `FAILED` or `INTERRUPTED` where execution permits; if the launcher itself
is forcibly killed, its last receipt may remain nonterminal. Do not treat that
as a completed run. Published captures keep their own validity even if annotation
later fails. No automatic restart or capture resume is attempted.

## Ground truth

After capture and verification, enter one hexadecimal address. The launcher
checks only the saved address pool, with its checksum; it does not reread target
memory. A truth outside the pool records `not_in_pool` and inserts no candidate.
Enter, `skip` or EOF saves an unlabeled case. Other candidates remain unlabeled,
not negative examples. Invalid truth input makes annotation fail while retaining
the validated capture and its pending annotation.

## Offline analysis

```powershell
python -B .\module2_pool_analysis.py `
    --case 'D:\cases\module2-case-a' --case 'D:\cases\module2-case-b' `
    --out 'D:\reports\2026-12-07\module2-analysis-01'
```

`--case` is repeatable. `--out` must be new and outside every input dataset.
The CER Python reader defaults to `sdk/python/cer_snapshot.py` beside the first
case's recorded CER executable; pass `--sdk-path` after relocating the SDK.
Only load the SDK from your trusted CER installation. No target attachment is
needed, and source datasets are never edited.

The official SDK first verifies snapshot hashes/structure. The analyzer then
reconciles request provenance, every pool/selection/discovery address, integer
query bytes, value observations and completeness. It streams candidates and
reads payloads in chunks of at most 64 KiB; it keeps a block-descriptor index
and per-offset aggregates, not the full pool or all payload bytes.

`summary.json` and `summary.md` contain per-case and combined counts, validity,
value changes, address residues modulo 4/8/16, and candidate-address region
attributes. Region gaps and undefined raw fields count as `unknown`. Window-byte
counts are candidate-weighted: shared bytes count for each candidate window.
Distinct cases retain their completeness and operation states.

Neighborhood words use offsets divisible by four relative to each candidate,
only when all four bytes fit in the captured window; offset zero is excluded.
Each offset reports valid/invalid observations, zero/u32=3 counts, u32/i32 ranges
and finite f32 ranges/nonfinite counts. Invalid bytes do not enter numeric
statistics; offsets absent from a differently sized window do not enter that
offset's denominator. Labels are opened after population statistics, then
reported separately with the positive address's neighborhood when present.
Unusable annotations are reported as invalid without changing pool statistics.

## Maintainer validation

Use the owned disposable fixture, not an existing application:

```powershell
$env:CER_MODULE2_NATIVE_TESTS = '1'
$env:CER_MODULE2_DLL = 'D:\armedforces.io-v2\reports\2026-12-07\cer-module2-pool-dll\cer_module2_pool_snapshot.dll'
python -B -m pytest tests/test_module2_pool_analysis.py tests/test_cer_module2_pool_snapshot.py -q `
    --basetemp reports/2026-12-07/module2-tests-new-run
```

Also rebuild and run `tests/test_cer_pool_snapshot.py` with its documented
`CER_POOL_NATIVE_TESTS=1` and `CER_POOL_DLL` settings to verify the original
interactive f32=100 source/DLL/compatibility entry points.
