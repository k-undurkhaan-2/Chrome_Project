# CER fixed quick-capture preset validation

Date: 2026-12-06 (Asia/Shanghai)

Branch: `codex/cer-initial-pool-dll`

## Change Summary

Added a separate quick DLL and packaged PowerShell launcher. The operator passes
the target PID before startup. The DLL fixes exact `f32=100`, epsilon zero,
256 bytes before and after, alignment one, start `0x0000000000000000` inclusive,
end `0xFFFFFFFFFFFFFFFF` exclusive, and a unique default output directory.
The only input prompt is `true_addr`, after capture and verification finish.

Both variants share the existing initial-pool, candidate-windows, region metadata,
saved-file verification, value-observation and independent completeness logic.
The configurable variant remains available. Quick builds record the preset and
compiler define in `build.json`; `capture.json` records `collector_mode=quick`.
The launcher rejects a missing/invalid PID and a mismatched package without
starting CER. It runs the DLL in the foreground with `--mode inproc`.

## Files Changed

- Modified `src/cer_pool_snapshot.cpp`: compile-time quick mode and the final
  `true_addr` prompt, reusing the normal collection and failure policy.
- Modified `src/Build-CerPoolSnapshot.ps1`: `-Quick`, separate artifacts, receipt
  fields, packaged launcher and ZIP contents.
- Added `src/Invoke-CerPoolQuick.ps1`: upfront PID, package verification, fixed
  output root and native DLL startup without configuration prompts.
- Added `tests/test_cer_pool_quick.py`: twelve opt-in native integration cases.
- Modified `docs/cer_initial_pool_snapshot.md`: ready-to-run quick command,
  fixed settings, output naming, packaging and rebuild instructions.
- Added `reports/2026-12-06/cer-quick-preset-validation.md`: this report.

## Suggested Commit Message

`feat(mvp0): add fixed quick capture preset and packaged launcher`

## Version Tag Recommendation

No new version tag recommended. This is an additional collector entry point,
not a new repository-wide release milestone.

## Validation

- Both variants built successfully using MSVC x64, C++17, `/W4 /WX /O2 /MT`.
- The requested distribution path now reports **CER v0.6.2**. All validation
  used this executable and its adjacent SDK, with V3 snapshot/region contracts.
- Quick integration suite: **12 passed in 23.75 seconds**. This covers direct
  DLL execution, the packaged launcher from a Unicode/spaced path and unrelated
  working directory, the source launcher, exact fixed parameters, default output
  directories, no setup prompts, and successful labeling with only one input line.
- Full process captures included all 9,004 known fixture matches, including
  9,001 unaligned pool values and the no-access/guard/reserved-boundary cases.
  The two launcher runs each recorded 27,032 total candidates, with
  `discovery_complete=true`, `capture_complete=false`,
  `region_metadata_complete=true`, and successful in-pool truth annotation.
- Quick skip/EOF retain an unlabeled capture. Invalid truth retains the
  published capture and records operation `FAILED`. Missing/zero/negative PID
  and wrong DLL checksum/profile stop before starting CER.
- ABI V3 exports, DLL/source/launcher/SDK/CLI hashes and all four ZIP members
  were checked. Saved snapshots passed CER's independent Python reader verifier.
- Regular collector regression: **60 passed in 175.57 seconds**, covering source,
  native DLL and compatibility entry points, completeness/failure classification,
  process identity and file/pool checks, region boundaries, zero results, value
  changes, byte validity, annotation preservation and packaged DLL receipts.
- `git diff --check` passed for the modified tracked sources and documentation.
- Generated artifacts and test evidence remain in ignored dated report folders.

Evidence:

- `reports/2026-12-06/cer-pool-validation/junit-quick-01.xml`
- `reports/2026-12-06/cer-pool-validation/junit-regular-quick-01.xml`
- `reports/2026-12-06/cer-pool-quick/build.json`

Quick artifacts:

| Artifact | Size | SHA-256 |
| --- | ---: | --- |
| `cer_pool_snapshot_quick.dll` | 567,808 bytes | `C775FDF9D159DA11206A766C3BAA116B2D0E19E45311874FAEE67F3835CD00F4` |
| `cer_pool_snapshot_quick.zip` | 272,549 bytes | `9D653E5FAB42C2511C976D8F997DE16D89EF65ED4016E4E58F0872558C8AA24F` |

Both reside in `reports/2026-12-06/cer-pool-quick/`. The ZIP contains the DLL,
`Invoke-CerPoolQuick.ps1`, `build.json` and `nlohmann-json-LICENSE.txt`.

## Notes

Ready-to-run PowerShell command (replace the example PID before starting):

```powershell
& 'D:\armedforces.io-v2\reports\2026-12-06\cer-pool-quick\Invoke-CerPoolQuick.ps1' -Action Start -TargetProcessId 44712
```

The launcher uses the repository output root recorded in its build receipt.
Each run creates `reports/YYYY-MM-DD/cer-pool-HHMMSS-PID-TICK`, where PID is the
collector process ID. The absolute dataset path is printed. It never asks for
an output location or changes an existing case. Rebuild with
`src/Build-CerPoolSnapshot.ps1 -Quick`; earlier packages remain usable through
their packaged launcher without depending on the current date.

The target remains live during collection, so discovery and window observation
are not an atomic process snapshot. Completeness remains independently recorded;
quick startup does not make an incomplete discovery eligible for complete-pool
evaluation. Enter/`skip` at `true_addr` leaves the dataset unlabeled.

All runtime tests used an owned disposable process. The example PID was not
attached to or sampled. No target-memory write is added to production code.
