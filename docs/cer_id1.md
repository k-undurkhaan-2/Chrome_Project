# Native ID1 for CER in isolated mode

The x64 C++ DLL extends the `ce_mvp.lua` ID1 path: explicit PID
attachment through CER, exact aligned writable-memory discovery, full-pool
Single baseline scoring, frozen choice prediction, typed-context refinement, first write with Float32
readback, and periodic maintenance of the selected address. It contains no Lua
interpreter, Python runtime, model training, candidate cap, or automatic rescan.

The launcher explicitly uses `isolated` mode: `cer.exe` attaches to the selected
target and loads `cer_id1.dll` in a separate `cer-script-host.exe`. Scanning and
writes use CER's external process-memory API. Neither the ID1 DLL nor CER's
injected host is loaded into the target. This keeps loading external when the
target has a DLL signature-admission policy; target process access rights still
apply.

## Build and package

Run `src/Build-CerId1.ps1 -BuildTests` with a v0.6.1 or v0.6.2 distribution and
its matching SDK installed. Pass `-CerPath` to select a particular installation.
MSVC x64 is required to build, and not required to run the DLL.
The default package is `reports/YYYY-MM-DD/cer-id1-isolated-build/cer_id1.zip`.
The ZIP contains the DLL, configuration, launcher, licenses, build hashes, and
this guide. The original Lua implementation remains the first-stage reference;
the context refinement is native-only on this experimental branch.

For a release build, pass both `-ReleaseVersion 2.0.0-alpha.1` and
`-SourceCommit <full-commit-sha>` with a new empty `-OutputDirectory`.
The version and source commit are recorded in `build.json`; the ZIP is named
`armedforces-io-v2.0.0-alpha.1-cpp-id1-win-x64.zip`. Release builds reject a
nonempty directory so an existing private configuration cannot be reused.

The entry exports `ce_script_abi_version() == 3` and `ce_script_main(CeApiV3*)`.
Use a Windows x64 CER package that includes `cer-script-host.exe` beside
`cer.exe` and supports `dll run --mode isolated`. This port is validated against
x64 targets. The launcher requires the external host and explicitly selects
`isolated`; it does not fall back to injection. The build receipt records
`launcher_mode` and `required_host`.
`dll run` loads and invokes the entry; merely loading the DLL does not start ID1.

## Start, status, stop

Extract the package into a writable folder. Edit `cer_id1.json` beside the DLL.
The example uses search 100, write 1250, a 100 ms monitor interval, and a 120 s
scan/ranking deadline. A numeric PID is required at Start. The launcher writes
the selected PID into this config; it never modifies the original Lua config.

```powershell
# In the extracted package directory; replace 1234 with the intended PID.
./Invoke-CerId1.ps1 -Action Start -TargetProcessId 1234

# In a second terminal, using the same package directory:
./Invoke-CerId1.ps1 -Action Status -TargetProcessId 1234
./Invoke-CerId1.ps1 -Action Stop -TargetProcessId 1234
```

Pass `-CerPath` for a different CLI installation, or `-DllPath` when using the
launcher in the repository. Start remains in the foreground. The separate
Stop operation signals an event and waits for the writer to finish; it reports
a pending stop if a synchronous CER call has not returned within 30 seconds.
It never terminates the target. A confirmed Stop means this invocation has
finished writing. Stop does not restore the old value. A new Start rereads the
config and rescans. One invocation per target PID is enforced across package
copies; one foreground launcher owns a package at a time.

Ctrl+C, CLI `stop`, and the invocation timeout use CER's isolated cancellation,
which can terminate and reap the companion host. A final STOPPED receipt may
therefore be absent; the launcher reports an orphaned running receipt as
INTERRUPTED with `session_active: false`. Use `-Action Stop` for an orderly stop
and a final receipt. Neither stop path terminates the target process.

For CLI sessions, set `target_pid` in the DLL's sibling JSON first:

```text
attach 1234
dll run "D:/package/cer_id1.dll" --mode isolated --timeout-ms 86400000 --background
jobs
stop
wait
```

The global invocation timeout defaults to 24 hours in the launcher and can be
changed using `-TimeoutMinutes`. The separate scan/ranking deadline prevents any partial/late result from being written;
a synchronous CER scan can return after that deadline before ID1 reports it.

## Preserved selection and write behavior

The scan searches exact uint32 Float32 bits in four-byte-aligned writable
private/image/mapped regions. JSON `start_address` and `stop_address` are paired
inclusive bounds, defaulting to `0x10000..0x7FFFFFFFFFFF`. CER's exclusive end is
computed internally. Search and write values are rounded to finite Float32.
An optional `target_value_pattern` must match the search bits.

Every discovered address is inspected, deduplicated and rechecked. The original
collector's immediate mismatch retry and delayed mismatch recheck are retained.
Seven neighboring words and the value word feed the same fixed local features,
full-cohort family penalties, baseline ordering and 86-dimensional frozen model.
Missing neighboring words remain missing. The native implementation includes
the two extra baseline penalties outside the model's 13 component columns.

The native `frozen_choice_context_v1` second stage refines every candidate within
2.0 frozen-score points of the maximum, including boundary ties. A sole band
member needs no extra read. Otherwise each band member receives one contiguous
260-byte read spanning offsets -128 through +128. The searched word is excluded
from context features; typed indicators describe zero, integer one, small or
aligned uint32, and bounded Float32 values. Fixed coefficients are recorded in
`reports/2026-12-06/id1-ranking/context-model.json`. Runtime fitting is absent.

Only the band is reordered; the remaining complete population retains its
frozen order. `model_score` remains the frozen score, and `context_score` records
the second-stage score when applied. `context_candidate_count` reports the extra
read count. The original 1e-10 ambiguity rule applies to the refined leaders.
An incomplete context read, changed searched value, cancellation or deadline
failure stops selection before writing. A baseline index sort avoids moving the
large scored records twice while preserving baseline ranks and recommendations.

The development report separates nested group-excluded accuracy from fitted
accuracy and native computation timing from live scan/read latency. The
four-byte scan alignment remains in force: unaligned labeled truth is not
recoverable by this second stage. This branch does not change the CT release.

A unique model leader within the original `1e-10` tie rule must pass its original
target-bit hard filter. Empty pools, ambiguous leaders, incomplete scans,
timeouts, identity failures and ranking errors never produce a write. Baseline
ACCEPT/REVIEW/REJECT is informational. There is no fallback to the baseline
winner and no address tie-break used to resolve model ambiguity.

The first write is unconditional after selection. Subsequent checks rewrite only
a finite value below the configured target, rereading immediately before writing
so a recovered equal/higher value is left alone. Each write checks both the byte
count and exact Float32 readback. The first unreadable/nonfinite value, failed
write or mismatching readback ends the session. Monitoring never reattaches,
rescans or chooses a different address.

## Status and validation

`cer_id1.<PID>.status.json` is an atomically replaced cached status. Status does
not read target memory. `host_pid` is the external companion PID and differs
from `target_pid`. It includes target creation time, counts,
chosen address, model/baseline scores, write/rewrite counts and stop reason.
The launcher checks the session mutex and marks an orphaned running receipt
INTERRUPTED. Status is refreshed on phase changes, writes and approximately once
per second while monitoring. A current-value display can therefore be stale.
`write_attempts` counts dispatched writes; `write_count` and `rewrite_count`
count writes whose readback was verified. `algorithm_compute_ms` measures native
scoring/model time after feature reads; it is not directly comparable to the Lua
timer's collection-plus-scoring duration. `scan_and_rank_ms` covers the full path
up to ranking completion. Failed configuration/attachment before runner startup
is reported by CER; a status file from an earlier run is not a new error receipt.

The scoring driver is a test-only executable and is not shipped in the ZIP.
Set `ID1_SCORE_DRIVER` to its absolute path and run
`python -m pytest tests/test_id1_cpp.py`. Parity also needs `lupa` and the original
Lua reference files `mvp0_candidate_report.lua` and `mvp0_frozen_choice.lua`.
The frozen Lua reference is tracked under `src/` and is not a DLL build/runtime dependency.
Set `ID1_LUA_REFERENCE_DIR` to a directory containing both files, or use the local
copies under `src/`. Missing reference files fail the parity checks once a
scoring driver is configured; an explicitly supplied invalid path also fails.
Native tests are opt-in through
`ID1_NATIVE_TESTS=1` and `ID1_DLL`; they create their own disposable target and
exercise the real CER isolated entry. They check the external host PID and
confirm that the target has neither `cer_id1.dll` nor `cer_injected_host.dll`
loaded. Never substitute an existing application for that test fixture.
Generated builds, status files and test output belong in dated `reports/` folders and must not be committed as runtime logs.

For ABI fault tests, set `ID1_RUNTIME_DRIVER` to the built
`id1_runtime_driver.exe` and run `python -m pytest tests/test_id1_runtime.py`.
This driver uses a fake memory map and tests short reads/writes, incomplete
discovery, page truncation, cancellation, hard-filter rejection, scan cleanup,
readback mismatch and a value recovering between monitor and rewrite reads.

The 2026-12-05 isolated validation passed all 14 integration tests on CER v0.6.1
and all 14 on v0.6.2 using the same DLL. The package was built with the installed
v0.6.2 SDK; its `cer.hpp` hash is identical to the retained v0.6.1 distribution.
The unchanged C++ algorithm/runtime previously passed 14 Lua/C++ parity tests
and 10 native ABI fault tests. The isolated tests include 9001
candidates across multiple scan pages, a model winner different from the
baseline winner, Unicode package paths, packaged Start/Status/Stop, CLI stop,
restart, duplicate start rejection, target exit and monitoring faults. The DLL
was built with warnings as errors and inspected through CER: x64, both required
ABI exports, and only `KERNEL32.dll` in its import table. This DLL dependency
check does not describe the separate CER executables' runtime dependencies.

Parity checks compare static observations. Isolated loading keeps the ID1 DLL
in the companion, but target memory can still change during collection. Offline
score parity does not assert identical candidate pools between separate live Lua
and isolated runs. Validate the intended application separately before treating
the port as a release checkpoint.
