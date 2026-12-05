# Native ID1 delivery

Branch: `codex/id1-cpp-dll` (created from `a0c7abd`). This report records the
implementation and validation; Git history records publication state.

## Change Summary

- Ported the current Single baseline and frozen choice predictor into typed C++17.
- Added a CER ABI V3 DLL with explicit attachment validation, full-pool aligned
  writable scanning, automatic Float32 writes/readback and periodic maintenance.
- Added Start/Stop/Status, per-target session exclusion, cached status, a build
  receipt and a redistributable local package. No Lua runtime is linked.
- Switched the launcher to explicit `isolated` execution to keep DLL loading
  outside the target. The companion is `cer-script-host.exe`; the launcher has
  no injection fallback. Selection and write algorithms are unchanged.
- Added host-PID/module assertions and cancellation-status coverage to the real
  integration suite. The new package uses a separate isolated build directory
  so the earlier package and its configured PID remain intact.

## Files Changed

- Updated `README.md` with build, configuration, Start/Status/Stop instructions,
  external-host behavior, and a link to the native ID1 guide.
- Modified `.gitignore` only by appending the native ID1 generated-output rule.
- Added `src/id1/scoring.hpp`, `src/id1/scoring.cpp`, `src/id1/runtime.cpp`,
  `src/id1/config.example.json`.
- Added `src/Build-CerId1.ps1`, `src/Invoke-CerId1.ps1`.
- Added `docs/cer_id1.md` and this delivery report.
- Added `tests/test_id1_cpp.py`, `tests/test_id1_runtime.py`,
  `tests/test_id1_native.py`, `tests/fixtures/id1_score_driver.cpp`,
  `tests/fixtures/id1_runtime_driver.cpp`, `tests/fixtures/id1_native_target.py`.

## Suggested Commit Message

`feat(mvp0): port ID1 screening and value maintenance to isolated CER DLL`

## Version Tag Recommendation

No new version tag recommended. The real isolated tests use owned disposable
targets; the intended application's live acceptance remains a separate check.

## Validation

- MSVC 19.44 x64 C++17 release build, `/W4 /WX /O2 /MT /fp:strict`, succeeded.
- Current installed CER reports `cer 0.6.2`; matching packaged SDK used. The
  retained v0.6.1 distribution was separately exercised with the same DLL.
  Both SDK header hashes match
  `292BBAB263AEAF46E3A60D854ABB426588DC2FDFAF29D8F8BA86728381DBC1BB`.
- The unchanged C++ implementation previously passed 14 offline parity tests.
  Baseline components, clone families, ranks,
  hard filters, recommendations and leaders matched Lua. Model/feature numeric
  tolerance is `1e-12`; the unchanged leader tie tolerance is `1e-10`.
- The unchanged C++ runtime previously passed 10 native ABI fault tests with a
  fake memory map and no target writes.
- All 14 isolated integration tests passed on v0.6.1 (9.97 s), and all 14 passed
  on v0.6.2 (10.44 s), using fresh owned targets. The DLL's host PID differed
  from both the target and launcher. Target-side module checks confirmed that
  neither `cer_id1.dll` nor `cer_injected_host.dll` was loaded in the target.
  A 9001-candidate case consumed multiple scan pages and selected a different
  model winner than the baseline winner.
- Verified packaged Start/Status/Stop, CLI stop, restart, no writes after stop,
  below-target rewrite, equal/higher preservation, duplicate start exclusion,
  invalid configuration, ambiguity, empty pools, timeout, target exit,
  unreadable/nonfinite values and failed writes.
- CER PE inspection verified x64, `ce_script_abi_version`, `ce_script_main`,
  and only `KERNEL32.dll` imports. No Lua/Python/compiler runtime is needed by
  the DLL; CER itself has separate packaged prerequisites.
- Publication checks rebuilt the DLL and both test drivers from the staged
  source snapshot with CER v0.6.1, without untracked Lua references or private
  configuration. All 10 ABI fault tests and 14 isolated integration tests passed;
  the 14 optional Lua parity tests correctly skipped in that snapshot.
- With the local Lua references explicitly supplied, all 14 parity tests and
  10 ABI fault tests passed again. All four README PowerShell examples parsed.
- `git diff --check` passed. Build/test/runtime outputs stay under ignored
  `reports/2026-12-05/cer-id1-*` directories.

## Notes

- Deliverable: `reports/2026-12-05/cer-id1-isolated-build/cer_id1.zip`; build hashes and
  reference-source hashes are in the adjacent `build.json`, together with
  `launcher_mode: isolated` and `required_host: cer-script-host.exe`.
- Configure the DLL's sibling JSON and select a PID explicitly. The existing
  local Lua configuration is unchanged. The example PID is zero until Start.
- Stop never restores an old value. A separate Stop event is acknowledged after
  the current native call returns. CLI stop/Ctrl+C/timeout can terminate and reap
  the external companion before a final receipt; Status reports an orphaned
  running receipt as INTERRUPTED/inactive. Neither stop path terminates the
  target. A scan/rank deadline rejects late results before any write.
- The ID1 DLL remains in the external companion. Target process access rights
  still apply. Static scoring parity does not establish identical candidate
  pools across separate live Lua and isolated runs.
- The current workspace's Lua ID1/frozen-reference files include pre-existing
  untracked content. Their local hashes are recorded for reproducibility;
  this task did not commit, replace, or publish those existing files.
- Lua parity can use `ID1_LUA_REFERENCE_DIR`; without the optional local frozen
  reference, those tests skip. Native build/runtime tests are independent of it.
- Generated packages, runtime status, and pre-existing unrelated workspace
  changes are excluded from the source commit.
