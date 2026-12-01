# CER distribution CLI path correction

Branch: `codex/cer-initial-pool-dll`

## Change Summary

- Updated the default CLI to the operator-specified
  `D:\Projects\cheat-engine-in-rust\target\dist\cer\cer.exe`.
- The build now prefers the SDK beside the executable. The distribution's
  `sdk/cer.hpp` was used to rebuild the x64 CER V2 DLL.
- Confirmed this executable supports native `dll run`. The launcher selects it
  and loads the precompiled collector directly, without a compiler or adapter.
- Added native DLL execution to all eight capture regression scenarios, while
  retaining the source and compatibility-entry cases. Snapshot verification now
  uses the packaged Python SDK. Updated the active guide and command examples.
- The C++ collector and its scan/window/annotation behavior are unchanged.

## Files Changed

- Modified `src/Build-CerPoolSnapshot.ps1`.
- Modified `src/Invoke-CerPoolSnapshot.ps1`.
- Modified `tests/test_cer_pool_snapshot.py`.
- Modified `docs/cer_initial_pool_snapshot.md`.
- Added `reports/2026-12-02/cer-distribution-cli-validation.md`.
- Generated ignored DLL, object, export, import-library and build-receipt files
  under `reports/2026-12-02/cer-pool-dll/`, and native test evidence under
  `reports/2026-12-02/cer-pool-tests-dist-r1/`.

## Suggested Commit Message

`fix(mvp0): use packaged CER CLI and SDK paths`

## Version Tag Recommendation

No new version tag recommended. This corrects the runtime location and validates
the existing collector against the intended distribution.

## Validation

- Actual CLI: `D:\Projects\cheat-engine-in-rust\target\dist\cer\cer.exe`.
- CLI version: `0.1.0`; native `dll run` confirmed from executable help and tests.
- CLI SHA-256:
  `82A6E02E3E9376D9087D48161A2761F8F4810414599648709EE744DF62CA3216`.
- SDK: `D:\Projects\cheat-engine-in-rust\target\dist\cer\sdk\cer.hpp`.
- MSVC x64 Release build with `/W4 /WX /O2 /MT` passed.
- DLL: `reports/2026-12-02/cer-pool-dll/cer_pool_snapshot.dll`, 343,040 bytes.
- DLL SHA-256:
  `ACD62ACC3E739CFD1916DAED21A9F9ECA9FE88E79F0347FA6C332E0F88CAAE72`.
- Native integration: **26 passed in 99.38 seconds**. Eight scenarios ran via
  source compilation, native DLL loading, and compatibility loading. Additional
  tests verified exports/build hashes and the PowerShell launcher's native DLL
  route with a Unicode/spaced DLL path.
- Every full-pool case retained all 9,001 unaligned candidates and their original
  scan observations, and passed CLI plus packaged Python snapshot verification.
- Both PowerShell scripts passed parser validation. `git diff --check` passed
  for tracked changes. New generated output directories are ignored by Git.

## Notes

- This report supplies the current CLI path and supersedes the old executable
  limitation in the 2026-12-01 delivery report. That report remains an accurate
  historical record of the earlier executable's tests.
- Run `src/Invoke-CerPoolSnapshot.ps1` with the delivered `-DllPath`, or invoke
  the new CLI's `dll run` with `--mode inproc --timeout-ms 7200000` and the target
  PID. The foreground mode allows the post-capture truth prompt to own stdin.
- Runtime loading through the new CLI does not need MSVC. Rebuilding the DLL
  and explicitly using the older CLI compatibility path still require it.
- Tests used only the disposable fixture process. No actual application was
  selected, and no commit, push, merge or tag was created.
