# Full initial candidate pool and window capture

This collector produces a fixed dataset for offline algorithm development:

1. Run one exact `f32 = 100` scan, with epsilon zero.
2. Save every discovered address, in ascending order, to `initial-pool.bin`.
3. Pass that same native scan handle to CER `candidate-windows`, using
   `source=current-scan`, `sampling=fixed`, and one frame.
4. After capture finishes, prompt for one known ground-truth address and save
   it separately to `annotation.json`.

There is no ranking, top-N limit, rescan, or target write. The default alignment
is one byte, so unaligned float matches are included. The default scan covers
all readable regions exposed by CER, with no writable/module/kind filter.
Restricted address ranges or larger alignment values deliberately narrow that
scope. Unreadable discovery regions and window bytes are reported as incomplete;
the collector does not claim those bytes were observed.

## Build the DLL

Requirements: Windows x64, Visual Studio C++ x64 Build Tools, and the packaged CER
SDK at `D:\Projects\cheat-engine-in-rust\target\dist\cer\sdk\cer.hpp`. The build
script prefers the SDK beside the chosen executable and also supports the source
checkout's release layout. Building needs no target process. From any PowerShell
working directory:

```powershell
& 'D:\armedforces.io-v2\src\Build-CerPoolSnapshot.ps1'
```

The default destination is
`D:\armedforces.io-v2\reports\YYYY-MM-DD\cer-pool-dll\cer_pool_snapshot.dll`.
The DLL exports `ce_script_abi_version()` returning `2` and
`ce_script_main(const CeApiV2*)`. It uses C++17, the x64 ABI and the static MSVC
runtime. `build.json` records source/SDK/CLI/DLL SHA-256 values and compiler path.
The build uses `/W4 /WX /O2`; compiler warnings fail the build.

Use `-OutputDirectory`, `-CerPath`, and `-SdkDirectory` for alternate locations.
Keep generated output under a dated `reports/` directory. Rebuild after editing
the collector; the launcher loads the supplied DLL without recompiling it.

## Capture interactively

For the DLL built on 2026-12-02:

```powershell
& 'D:\armedforces.io-v2\src\Invoke-CerPoolSnapshot.ps1' `
    -DllPath 'D:\armedforces.io-v2\reports\2026-12-02\cer-pool-dll\cer_pool_snapshot.dll'
```

The launcher first asks for the target PID. Alternatively pass
`-TargetProcessId 1234`, replacing `1234` with the intended process ID.
`-DllPath` can be omitted when using the default build from the current date.
The default CER executable is the user-specified
`D:\Projects\cheat-engine-in-rust\target\dist\cer\cer.exe`.

The collector prompts in this order; Enter accepts each bracketed default:

| Prompt | Default / interpretation |
| --- | --- |
| Window bytes before | 256 |
| Window bytes after | 256 |
| Scan alignment | 1 byte, includes unaligned matches |
| Scan start | `0x0000000000000000`, inclusive |
| Scan end | `0xFFFFFFFFFFFFFFFF`, exclusive |
| New output directory | A unique `reports/YYYY-MM-DD/cer-pool-...` directory |
| Known ground-truth address | Required **after** scan and window publication |

The default window is `[address - 256, address + 4 + 256)`, 516 bytes in total.
Sizes can be changed for each run. Start/end and truth addresses are hexadecimal
with or without `0x`; sizes/alignment are decimal unless prefixed with `0x`.
Existing output directories are rejected so a new run cannot overwrite a case.

The current distribution executable supports native `dll run`. The launcher
detects it from `--help` and loads the built DLL directly, without invoking a
compiler or compatibility adapter. Running the prebuilt DLL through this CLI
does not require MSVC on the capture machine.

When explicitly pointed at an older CLI without `dll run`, the launcher retains
the `cpp` fallback: CER compiles/caches `src/cer_pool_snapshot_loader.cpp`, which
loads the DLL and forwards the V2 API. Only that fallback needs MSVC during
capture. Its absolute DLL path is passed through `CER_POOL_SNAPSHOT_DLL`, and
the launcher restores any prior environment value afterward.

All interactive runs use a foreground startup command with `--mode inproc`.
The CER REPL, command files and background jobs also consume stdin; isolated
hosts do not provide interactive stdin. Those forms, and `--json`, are rejected
before capture. `-TimeoutMinutes` defaults to 120 and covers both collection and
answer entry. In-process timeout/cancellation is cooperative; if waiting for
console input, press Enter after cancellation so the input call can return.

With the current CLI, the equivalent direct command is:

```powershell
& 'D:\Projects\cheat-engine-in-rust\target\dist\cer\cer.exe' --pid 1234 `
    dll run 'D:\armedforces.io-v2\reports\2026-12-02\cer-pool-dll\cer_pool_snapshot.dll' `
    --mode inproc --timeout-ms 7200000
```

## Dataset and answer contract

| File | Contents |
| --- | --- |
| `capture.json` | Scan/window parameters, initial/captured counts, status and completeness |
| `scan.json` | Native scan status, candidate count and discovery completeness |
| `initial-pool.bin` | Every initial address as a little-endian unsigned 64-bit integer; no header or values, exactly `count * 8` bytes |
| `snapshot-request.json` | Exact request used for the fixed candidate-window capture |
| `windows.cersnap/` | CER manifest, process identity, immutable selection, original scan values, window bytes, validity masks and observation times |
| `annotation.json` | Independent ground-truth label; never an input to discovery or window selection |

`windows.cersnap` is a directory, not a single file. Its manifest identifies the
published frame directory. In that frame, `selection.bin` preserves every
candidate-to-window mapping, and `discovery.bin` stores the original scan
observations as little-endian `(u64 address, f32 value)` records. The standalone
`initial-pool.bin` is an address-only index. Do not parse it as `(address, value)`.

Overlapping windows share CER payload blocks, while all candidates remain in
the selection. Do not assume one file or one block per candidate. `data.bin`
contains captured bytes; `valid.bin` identifies readable bytes. Unreadable bytes
are storage placeholders and must not be treated as observed zero values.
Scanning and window reads occur at different times in a running process; this
is not an atomic process snapshot. A candidate remains selected if its value
changes after discovery.

Once capture has been published, the collector releases the scan handle and
creates a pending annotation before prompting. Successful annotation contains:

```json
{
  "schema": "cer-ground-truth/v1",
  "snapshot": "windows.cersnap",
  "frame": 0,
  "value_type": "f32",
  "source": "operator",
  "other_candidates": "unlabeled",
  "status": "labeled",
  "label": "positive",
  "ground_truth_address": "0x0000000012345678",
  "in_initial_pool": true,
  "candidate_key": "address:0000000012345678:08"
}
```

The address above is illustrative. Invalid or overflowing hexadecimal input is
prompted again. A valid truth address outside the pool is still recorded, with
`in_initial_pool=false` and `candidate_key=null`; no candidate is inserted and
no new scan runs. All other candidates remain unlabeled. An EOF leaves the
published dataset and `status=pending`, `ground_truth_address=null`; the process
returns a failure instead of inventing a label.

Incomplete reads retain the candidate set, byte validity and explicit
`complete=false`. The answer can still be saved after that capture; the command
returns nonzero to distinguish this result from a complete, labeled case. A
capture failure before publication does not request truth. Previously published
CER frames survive subsequent errors. Check `capture.json`, `scan.json`,
`annotation.json` and the CER frame statistics together.

## Offline verification and algorithm input

Replace the example case directory with the printed output directory:

```powershell
& 'D:\Projects\cheat-engine-in-rust\target\dist\cer\cer.exe' snapshot verify `
    'D:\armedforces.io-v2\reports\2026-12-02\cer-pool-example\windows.cersnap'
```

The CER Python SDK can read the dataset without a live process:

```python
from pathlib import Path
import sys

sys.path.insert(0, r"D:\Projects\cheat-engine-in-rust\target\dist\cer\sdk\python")
from cer_snapshot import Dataset

case = Path(r"D:\armedforces.io-v2\reports\2026-12-02\cer-pool-example")
dataset = Dataset(case / "windows.cersnap")
dataset.verify()
for candidate in dataset.iter_samples(0):
    data, valid = dataset.read_window(
        0, int(candidate["window_start"], 16), candidate["window_length"]
    )
    # Compute features/ranking from data and valid. Open annotation.json only
    # in the evaluation stage, after predictions have been produced.
```

The simple per-window accessor is convenient for prototypes. For large pools,
stream `iter_blocks(0)` and join sorted candidate ranges to the blocks to avoid
repeated block traversal. Use `iter_window` for individual windows above 16 MiB.

## Native regression tests

The fixture allocates its own Windows memory and exposes 9,001 unaligned
matches, exceeding one 8,192-address collector page. Tests exercise the source
entry, native `dll run`, and compatibility entry through the configured CER
executable. They also verify the DLL exports/build receipt and that the
PowerShell launcher selects native DLL loading with Unicode paths. The packaged
Python SDK independently verifies the generated snapshots. No existing
application is selected by the tests.

```powershell
$env:CER_POOL_NATIVE_TESTS = '1'
$env:CER_POOL_DLL = 'D:\armedforces.io-v2\reports\2026-12-02\cer-pool-dll\cer_pool_snapshot.dll'
& 'D:\armedforces.io-v2\.venv\Scripts\python.exe' -B -m pytest `
    'D:\armedforces.io-v2\tests\test_cer_pool_snapshot.py' -q `
    --basetemp 'D:\armedforces.io-v2\reports\2026-12-02\cer-pool-tests-manual-01'
```

Use a fresh `--basetemp` path for each retained run. Generated DLL/cache/capture
and test output under `reports/*/cer-pool-*/` is ignored by the repository.
