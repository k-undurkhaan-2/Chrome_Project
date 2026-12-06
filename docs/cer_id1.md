# Native ID1 v2.1.0 for CER in isolated mode

**Release preparation: not published yet.** The operator has confirmed manual
acceptance of the C++ v2.1.0 path. This acceptance does not cover the Lua path,
whose intended-application manual acceptance remains pending. See the
[release notes](https://github.com/k-undurkhaan-2/Chrome_Project/blob/release/id1-v2.1.0/docs/releases/v2.1.0.md)
for version-specific validation scope.

The x64 C++ DLL implements the current `ce_mvp.lua` ID1 path: explicit PID
attachment through CER, exact aligned writable-memory discovery, full-pool
Single baseline scoring, frozen choice prediction, typed-context refinement,
first write with Float32 readback, and periodic maintenance of the selected
address. It contains no Lua
interpreter, Python runtime, model training, candidate cap, or automatic rescan.

The launcher explicitly uses `isolated` mode: `cer.exe` attaches to the selected
target and loads `cer_id1.dll` in a separate `cer-script-host.exe`. Scanning and
writes use CER's external process-memory API. Neither the ID1 DLL nor CER's
injected host is loaded into the target. This keeps loading external when the
target has a DLL signature-admission policy; target process access rights still
apply.

## Requirements and package contents

Install a Windows x64 CER v0.6.1 or v0.6.2 distribution separately. It must
include `cer-script-host.exe` beside `cer.exe`, support ABI V3 and
`dll run --mode isolated`. No compiler, Python or Lua interpreter is needed to
run the prebuilt DLL. The launcher requires the external host and does not
fall back to injection.

The eight shipped files are `cer_id1.dll`, `cer_id1.json`, `Invoke-CerId1.ps1`,
`build.json`, `algorithm.json`, `README.md`, `LICENSE` and
`nlohmann-json-LICENSE.txt`. The build receipt identifies version 2.1.0, its
source commit, frozen algorithm provenance and file hashes.

## Start, status, stop

Extract the package into a writable folder. Edit `cer_id1.json` beside the DLL.
The new-install configuration uses PID 0, search 100, write 1250, a 100 ms
monitor interval, and a 120 s scan/ranking deadline. A numeric PID is required at Start. The launcher writes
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

## Status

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

## Upgrade and troubleshooting

Stop the old session, extract into a separate writable folder, and retain your
existing configuration. Compare it with the new public defaults before Start;
existing settings are not migrated automatically. The launcher updates only
the selected PID when starting.

- If the launcher cannot find CER, pass the full `cer.exe` path with `-CerPath`.
  Check that `cer-script-host.exe` is present in the same installation.
- If PowerShell blocks the script, invoke it with `powershell -NoProfile
  -ExecutionPolicy Bypass -File .\Invoke-CerId1.ps1` and the same arguments.
  This does not change the persistent execution policy.
- An `INTERRUPTED` receipt means the recorded session is no longer active.
  Check the foreground terminal for the preceding error before starting again.
- A previous status file does not describe a new invocation that failed before
  runner startup. Configuration and attachment errors are reported by CER.

For building from source, test drivers and release validation, use the
[maintainer workflow](https://github.com/k-undurkhaan-2/Chrome_Project/blob/release/id1-v2.1.0/docs/release-process.md).
