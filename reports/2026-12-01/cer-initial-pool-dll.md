# CER initial pool DLL delivery

Date: 2026-12-01

Branch: `codex/cer-initial-pool-dll`

Base commit: `8386e0e71762a92bbb1f65c88960099a5d6e4426`

## Change Summary

- Adopted the existing uncommitted collector and launcher, as requested, and
  added a standalone x64 CER V2 DLL build plus a compatibility loader.
- The collection contract is one exact `f32=100` scan, all discovered addresses,
  fixed candidate windows from the same scan handle, then a separate positive
  ground-truth annotation. Default windows are 256 bytes before and 256 bytes
  after the four-byte float; runtime overrides remain available.
- The launcher detects `dll run` support. The supplied CLI lacks that command,
  so it compiles/caches the small C++ adapter and invokes the prebuilt collector
  DLL with the same native V2 API.
- Interactive JSON execution is rejected before capture to protect the prompt
  stream. Tests now exercise both source and DLL paths and correctly distinguish
  the address-only pool index from CER's original address/value observations.

## Files Changed

- Modified existing uncommitted `src/cer_pool_snapshot.cpp`.
- Modified existing uncommitted `src/Invoke-CerPoolSnapshot.ps1`.
- Modified existing uncommitted `tests/test_cer_pool_snapshot.py`.
- Added `src/Build-CerPoolSnapshot.ps1`.
- Added `src/cer_pool_snapshot_loader.cpp`.
- Added `docs/cer_initial_pool_snapshot.md`.
- Added this report, `reports/2026-12-01/cer-initial-pool-dll.md`.
- Generated local build artifacts under `reports/2026-12-01/cer-pool-dll/` and
  native evidence under `reports/2026-12-01/cer-pool-tests-dll-r1/`; both are ignored.
- Reused `tests/fixtures/cer_pool_target.py` without modification. That existing
  untracked fixture is required when committing the collector test suite.

## Suggested Commit Message

`feat(mvp0): package full initial-pool snapshot collector as CER DLL`

## Version Tag Recommendation

No new version tag recommended. This is a dedicated collector delivery validated
on disposable targets, not a repository-wide release or real-target checkpoint.

## Validation

- MSVC 14.44.35207, C++17, x64, Release, `/W4 /WX /O2 /MT`: build passed.
- Built `reports/2026-12-01/cer-pool-dll/cer_pool_snapshot.dll`, 343,040 bytes.
- DLL SHA-256:
  `FC8C5CE39D31C5A89445850785CF022B1982F28EB3F0ECFEE18590ACA2CED292`.
- Verified PE AMD64/DLL flags, ABI version 2 and null-API rejection by the export.
- Verified build receipt hashes against the DLL and source.
- Used the exact supplied executable:
  `D:\Projects\cheat-engine-in-rust\target\release\cer.exe`, version `0.1.0`,
  SHA-256 `7FBB9FBC220C33AFF9E290B36D72D10248CD438A6FD6ED4D309E441839C5AF31`.
- Native integration: **18 passed in 106.22 seconds** using
  `tests/test_cer_pool_snapshot.py`, opt-in environment enabled, and the built DLL.
- The eight scenarios were exercised for both C++ source and precompiled DLL:
  all 9,001 unaligned matches across the 8,192-address pagination boundary;
  independent truth outside the pool and invalid-input retry; EOF with pending
  annotation; unreadable window with retained candidate; zero matches; existing
  output preservation; isolated-mode rejection; default windows/alignment.
- Additional tests checked DLL exports/build receipt and the actual PowerShell
  launcher loading a DLL copied to a Unicode/spaced directory.
- The full-pool tests checked every original `(address, f32)` discovery record
  and every candidate/window mapping, then passed both CER CLI verification and
  the independent checksumming Python reader.
- PowerShell parser validation passed for both scripts. `git diff --check`
  passed for tracked changes. Generated output paths are ignored by Git.
- No unrelated regression suite or existing application was run.

## Notes

- Capture is observational and uses live memory; discovery and window reads are
  not an atomic snapshot. Completeness and per-byte validity remain explicit.
- The answer is operator supplied and is not independently verified. Other
  candidates remain unlabeled. An out-of-pool answer never changes the pool.
- With the supplied older CLI, the fallback needs installed MSVC build tools for
  its adapter. Native `dll run` routing is prepared but cannot be integration
  tested against this executable because it does not implement that command.
- Run `src/Invoke-CerPoolSnapshot.ps1` with the delivered `-DllPath` and the
  intended PID to collect a real case. No intended application PID was supplied
  for this implementation task; only the disposable fixture was used.
- Existing unrelated working-tree changes were preserved. No commit, push,
  pull request, merge, or version tag was created.
