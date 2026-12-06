# Native ID1 v2.1.0 for CER in isolated mode

**Release preparation: not published yet.** The operator has confirmed manual
acceptance of the C++ v2.1.0 path. This acceptance does not cover the Lua path,
whose intended-application manual acceptance remains pending. Current candidate
checks are recorded separately from the historical evidence below.

The x64 C++ DLL implements the current `ce_mvp.lua` ID1 path: explicit PID
attachment through CER, exact aligned writable-memory discovery, full-pool
Single baseline scoring, frozen choice prediction, typed-context refinement,
first write with Float32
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
The default package is `reports/YYYY-MM-DD/cer-id1-v2.1.0-build/armedforces-io-v2.1.0-cpp-id1-win-x64.zip`.
The ZIP contains the DLL, configuration, launcher, licenses, build hashes,
algorithm provenance, and this guide. `version.hpp` defines product version
2.1.0; the DLL's Windows version resource, runtime status, and `build.json`
report that version. Ordinary development builds retain a test-package marker
and prerelease resource flag; they preserve an existing sibling configuration.
Release builds require both `-ReleaseVersion 2.1.0` and `-SourceCommit` with the
full commit SHA of the clean source export. They reject a nonempty output
directory or a version mismatch, use the public PID-zero configuration and set
the DLL's final release resource flag and description.

```powershell
$cer = 'C:\Tools\cer\cer.exe'
# Run in a clean export; replace the placeholders with actual values.
.\src\Build-CerId1.ps1 -CerPath $cer -OutputDirectory <empty-output-directory> -ReleaseVersion 2.1.0 -SourceCommit <full-source-commit> -BuildTests
```

The eight shipped files are `cer_id1.dll`, `cer_id1.json`, `Invoke-CerId1.ps1`,
`build.json`, `algorithm.json`, `README.md`, `LICENSE` and
`nlohmann-json-LICENSE.txt`. Test drivers built by `-BuildTests` stay outside the
ZIP. `build.json` records `package_kind: release`, the source commit, compiler,
CER/SDK hashes, frozen algorithm provenance, source hashes and shipped file hashes.

The algorithm is frozen from `experimental/id1-ranking-20261206`, commit
`b96abe351a44b908041d3baa777093684cf02fef`. `algorithm.json` identifies the model
and its source hash. The original Lua implementation remains the first-stage
reference; the native context stage performs no fitting at runtime.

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
$cer = 'C:\Tools\cer\cer.exe'
./Invoke-CerId1.ps1 -Action Start -TargetProcessId 1234 -CerPath $cer

# In a second terminal, using the same package directory:
./Invoke-CerId1.ps1 -Action Status -TargetProcessId 1234
./Invoke-CerId1.ps1 -Action Stop -TargetProcessId 1234
```

Pass `-CerPath` to select your CLI installation, or `-DllPath` when using the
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

v2.1.0 adds the frozen `frozen_choice_context_v1` second stage. Every
candidate within 2.0 first-stage score points of the leader, including boundary
ties, enters the refinement band. A single band member requires no extra read.
Otherwise each member gets one complete 260-byte read from -128 through +128
bytes. Seven typed indicators at each of the 64 neighboring word offsets feed
the frozen ridge-1 model; the searched value is excluded from those features
and must still match the sampled value. Only the band is reordered.

A short or failed context read, changed searched value, cancellation or timeout
ends selection before any write. There is no context fallback or candidate cap.
`context_candidate_count` reports the number of refined candidates;
`context_score` is present when refinement was applied. `model_score` still
reports the original frozen first-stage score. `algorithm_compute_ms` now also
includes the context reads and refinement, so it is not pure CPU time.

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
not read target memory. `version` is `2.1.0` and `ranking_model` is
`frozen_choice_context_v1`. `host_pid` is the external companion PID and differs
from `target_pid`. It includes target creation time, counts,
chosen address, model/baseline scores, write/rewrite counts and stop reason.
The launcher checks the session mutex and marks an orphaned running receipt
INTERRUPTED. Status is refreshed on phase changes, writes and approximately once
per second while monitoring. A current-value display can therefore be stale.
`write_attempts` counts dispatched writes; `write_count` and `rewrite_count`
count writes whose readback was verified. `algorithm_compute_ms` includes
first-stage scoring and the context read/refine phase; it is not directly comparable to the Lua collection-plus-scoring timer. `scan_and_rank_ms` covers the full path
up to ranking completion. Failed configuration/attachment before runner startup
is reported by CER; a status file from an earlier run is not a new error receipt.

The scoring driver is a test-only executable and is not shipped in the ZIP.
Set `ID1_SCORE_DRIVER` to its absolute path and run
`python -m pytest tests/test_id1_cpp.py`. Parity also needs `lupa` and the original
Lua reference files `mvp0_candidate_report.lua` and `mvp0_frozen_choice.lua`.
Both reference modules are tracked under `src/`; they are not DLL build/runtime
dependencies. Set `ID1_LUA_REFERENCE_DIR` to the clean export's `src/` directory
for release checks. An explicitly supplied invalid reference path fails the tests.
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

The earlier v2.1.0 test-build validation passed 14 first-stage Lua/C++ parity tests, 23 frozen
context/model tests, and 15 native ABI tests. CER v0.6.1 passed all 15 isolated
integration tests; the same DLL and launcher extracted from the ZIP passed all
15 on v0.6.2. These cases include 2101 ambiguous context-band members, 9001
scanned candidates, a context-selected winner, cancellation, duplicate starts,
monitoring faults, and packaged Start/Status/Stop with version checks.

That test build used MSVC C++17 with warnings as errors. CER inspection confirmed x64,
both ABI entry exports, and only KERNEL32.dll imports. The DLL's file and product
versions were 2.1.0 with a prerelease flag, and its package manifest identified the
same version and frozen algorithm. These checks do not describe CER's separate
runtime dependencies or establish live accuracy on the intended application.

Parity checks compare static observations. Isolated loading keeps the ID1 DLL
in the companion, but target memory can still change during collection. Offline
score parity does not assert identical candidate pools between separate live Lua
and isolated runs. Validate the intended application separately before treating
the port as a release checkpoint.

## v2.1.0 acceptance and candidate checks

The operator has already reported successful intended-application C++ testing.
Preserve that scope in release notes. Packaging checks exercise disposable
targets and verify the final extracted DLL and launcher; they do not turn the
pending Lua manual acceptance into a completed result.

Run the packaged Start/Status/Stop workflow on the selected test PID. Confirm
`version: 2.1.0`, `ranking_model: frozen_choice_context_v1`, and
`state: MONITORING`, then check the selected address and verified write count.
A close-candidate case should report at least two `context_candidate_count`;
a sole candidate reports zero. Lowering the value should cause a verified
rewrite; Stop should leave the target alive and prevent further maintenance.

Native tests include first-stage Lua parity, frozen context coefficient parity,
full-band refinement, context read/value/cancellation faults, and real CER
isolated execution on owned disposable processes. The experimental evaluation
used five process groups; its accuracy and computation measurements are not
acceptance results for a new live target. Four-byte alignment is unchanged.
