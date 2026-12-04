# Full initial candidate pool and window capture

This collector produces a fixed dataset for offline algorithm development:

1. Run one exact `f32 = 100` scan, with epsilon zero.
2. Save every discovered address, in ascending order, to `initial-pool.bin`.
3. Pass that same native scan handle to CER `candidate-windows`, using
   `source=current-scan`, `sampling=fixed`, and one V3 frame. Save every full
   native region intersecting those windows, including its raw Windows fields.
4. After capture finishes, prompt for one known ground-truth address and save
   it separately to `annotation.json`.

There is no ranking, top-N limit, rescan, or target write. The default alignment
is one byte, so unaligned float matches are included. The default scan covers
all readable regions exposed by CER, with no writable/module/kind filter.
Restricted address ranges or larger alignment values deliberately narrow that
scope. Unreadable discovery regions and window bytes are reported as incomplete;
the collector does not claim those bytes were observed.

## Build the DLL

Requirements: Windows x64, CER **v0.6.1 or later**, Visual Studio C++ x64 Build
Tools, and the matching packaged CER SDK at
`D:\Projects\cheat-engine-in-rust\target\dist\cer\sdk\cer.hpp`. The build
script prefers the SDK beside the chosen executable and also supports the source
checkout's release layout. Building needs no target process. From any PowerShell
working directory:

```powershell
& 'D:\armedforces.io-v2\src\Build-CerPoolSnapshot.ps1'
```

The default destination is
`D:\armedforces.io-v2\reports\YYYY-MM-DD\cer-pool-dll\cer_pool_snapshot.dll`.
The DLL exports `ce_script_abi_version()` returning `3` and
`ce_script_main(const CeApiV3*)`. It uses C++17, the x64 ABI and the static MSVC
runtime. `build.json` records source/SDK/CLI/DLL SHA-256 values, CLI version,
required snapshot version/control operation and compiler path.
The build uses `/W4 /WX /O2`; compiler warnings fail the build.

Before asking for configuration, the collector probes the `regions-query`
operation with an empty range list. This performs no target-memory query. Older
V3 hosts without that operation fail with
`BLOCKED_BY_CER_REGION_METADATA_CONTRACT`. An ABI version alone does not prove
that native metadata is supported. The actual observations come from each
snapshot frame; `region-capability.json` is only the capability probe receipt.

Use `-OutputDirectory`, `-CerPath`, and `-SdkDirectory` for alternate locations.
Keep generated output under a dated `reports/` directory. Rebuild after editing
the collector; the launcher loads the supplied DLL without recompiling it.

## Capture interactively

For the DLL built on 2026-12-04:

```powershell
& 'D:\armedforces.io-v2\src\Invoke-CerPoolSnapshot.ps1' `
    -DllPath 'D:\armedforces.io-v2\reports\2026-12-04\cer-pool-dll\cer_pool_snapshot.dll'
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

The `cpp` compatibility entry remains available for hosts with the required
metadata capabilities: CER compiles/caches `src/cer_pool_snapshot_loader.cpp`,
which loads the DLL and forwards the V3 API. That entry needs MSVC during
capture. Its absolute DLL path is passed through `CER_POOL_SNAPSHOT_DLL`, and
the launcher restores any prior environment value afterward. It does not add
missing metadata support to an older CLI.

All interactive runs use a foreground startup command with `--mode inproc`.
The CER REPL, command files and background jobs also consume stdin; isolated
hosts do not provide interactive stdin. Those forms, and `--json`, are rejected
before capture. `-TimeoutMinutes` defaults to 120 and covers both collection and
answer entry. In-process timeout/cancellation is cooperative; if waiting for
console input, press Enter after cancellation so the input call can return.

With the current CLI, the equivalent direct command is:

```powershell
& 'D:\Projects\cheat-engine-in-rust\target\dist\cer\cer.exe' --pid 1234 `
    dll run 'D:\armedforces.io-v2\reports\2026-12-04\cer-pool-dll\cer_pool_snapshot.dll' `
    --mode inproc --timeout-ms 7200000
```

## Dataset and answer contract

| File | Contents |
| --- | --- |
| `capture.json` | `cer-initial-pool/v2`: scan/window parameters, counts, status, overall completeness and region-field locations |
| `scan.json` | Native scan status, candidate count and discovery completeness |
| `region-capability.json` | Empty-range native query response proving operation availability; not the sampled region data |
| `initial-pool.bin` | Every initial address as a little-endian unsigned 64-bit integer; no header or values, exactly `count * 8` bytes |
| `snapshot-request.json` | Exact request used for the fixed candidate-window capture |
| `windows.cersnap/` | V3 manifest, process identity, immutable selection, original scan values, window bytes, byte validity, native regions and observation times |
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

The published frame's `regions` array preserves each OS region's original
`base` and `size`; the address range is `[base, base + size)`. A region is not
clipped to a window or payload block. Multiple windows can share one region,
and one window can intersect multiple regions, including no-access, guarded,
reserved and free spans. Each region's `win32` object contains:

| Field | Meaning | `valid_fields` bit |
| --- | --- | --- |
| `state` | Raw Windows memory state | 1 |
| `protect` | Current page protection, including modifier flags | 2 |
| `type` | Raw Windows memory type | 4 |
| `allocation_base` | Original allocation base address | 8 |
| `allocation_protect` | Initial allocation protection | 16 |

Only consume a raw field when its bit is set in `win32.valid_fields`. Reserved
regions have undefined `protect`; free regions have only valid `state`.
An unavailable allocation protection also has its bit cleared. Stored raw zero
values with cleared bits are not observations. Allocation base may differ from
region base, and allocation protection may differ from current protection.

`region_query.started_us` and `finished_us` delimit metadata observation.
`region_query.errors` records query failures and unconfirmed selected intervals,
with the original Win32 error when available. `stats.region_metadata_complete`
describes region coverage, while `stats.capture_complete` describes bytes and
`stats.discovery_complete` describes the scan. Complete metadata does not imply
readable bytes. Overall `capture.json.complete` requires all three. Queries and
byte reads happen at different times; neither the collector nor CER freezes the
target into an atomic snapshot.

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

Incomplete reads or region queries retain the candidate set, validity and explicit
`complete=false`. The answer can still be saved after that capture; the command
returns nonzero to distinguish this result from a complete, labeled case. A
capture failure before publication does not request truth. Previously published
CER frames survive subsequent errors. Check `capture.json`, `scan.json`,
`annotation.json` and the CER frame statistics together.

## Offline verification and algorithm input

Replace the example case directory with the printed output directory:

```powershell
& 'D:\Projects\cheat-engine-in-rust\target\dist\cer\cer.exe' snapshot verify `
    'D:\armedforces.io-v2\reports\2026-12-04\cer-pool-example\windows.cersnap'
```

The CER Python SDK can read the dataset without a live process:

```python
from pathlib import Path
import sys

sys.path.insert(0, r"D:\Projects\cheat-engine-in-rust\target\dist\cer\sdk\python")
from cer_snapshot import Dataset

case = Path(r"D:\armedforces.io-v2\reports\2026-12-04\cer-pool-example")
dataset = Dataset(case / "windows.cersnap")
dataset.verify()
assert dataset.frame(0)["version"] == 3
field_bits = {"state": 1, "protect": 2, "type": 4,
              "allocation_base": 8, "allocation_protect": 16}
for candidate in dataset.iter_samples(0):
    start = int(candidate["window_start"], 16)
    length = candidate["window_length"]
    data, valid = dataset.read_window(
        0, start, length
    )
    observation = dataset.window_regions(0, start, length)
    region_features = []
    for region in observation["regions"]:
        raw = region["win32"]
        attributes = {name: raw[name] if raw["valid_fields"] & bit else None
                      for name, bit in field_bits.items()}
        region_features.append({
            "start": int(region["base"], 16),
            "end": int(region["base"], 16) + region["size"],
            **attributes,
        })
    # Use valid bytes and valid attributes only. Keep query errors/completeness
    # as missing-data signals. Open annotation.json only after predictions.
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

Region assertions compare the saved fields to an independent read-only
`VirtualQueryEx` query against the fixture. Boundary cases cover no-access,
`PAGE_GUARD`, and reserved spans, including cases where allocation/current
protection and allocation/region base differ. The production collector obtains
metadata through CER; the direct Windows query is only a test oracle.
An additional direct-DLL test accepts all scan/window defaults, scans the whole
fixture process, and checks that every known fixture candidate survives into
the saved selection even when some windows have unreadable bytes.

```powershell
$env:CER_POOL_NATIVE_TESTS = '1'
$env:CER_POOL_DLL = 'D:\armedforces.io-v2\reports\2026-12-04\cer-pool-dll\cer_pool_snapshot.dll'
& 'D:\armedforces.io-v2\.venv\Scripts\python.exe' -B -m pytest `
    'D:\armedforces.io-v2\tests\test_cer_pool_snapshot.py' -q `
    --basetemp 'D:\armedforces.io-v2\reports\2026-12-04\cer-pool-tests-manual-01'
```

Use a fresh `--basetemp` path for each retained run. Generated DLL/cache/capture
and test output under `reports/*/cer-pool-*/` is ignored by the repository.

CER v0.6.1 bounds persisted frame metadata at 16 MiB. A case exceeding the
region/metadata budget fails publication explicitly; the collector does not
truncate the initial candidate pool to fit it. Existing V1/V2 snapshots remain
historical data and cannot acquire native fields retroactively. Start a new
capture with this DLL for metadata-based analysis.
