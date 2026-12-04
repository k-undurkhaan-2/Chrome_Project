# CER v0.6.1 initial-pool sampling validation

Date: 2026-12-04 (Asia/Shanghai)

Branch: `codex/cer-initial-pool-dll`

## Change Summary

The collector now uses the CER V3 native API and the V3 candidate-window format
to retain full operating-system region boundaries and raw Windows metadata for
offline algorithm development. It probes `regions-query` before configuration,
then performs one exact native `f32=100` scan, persists every discovered address,
and captures all selected windows using that same scan handle. Ground truth is
requested after capture and saved independently in `annotation.json`.

Default windows remain 256 bytes before and after the 4-byte float. Alignment is
one byte, and the default scan range is the full process address space. Users
can change the window sizes, alignment and address range at runtime.

Each intersecting region retains its original `base,size` and the raw
`state,protect,type,allocation_base,allocation_protect` fields. The snapshot
also records field validity, process identity, metadata query times and query
gaps. Shared windows do not duplicate or truncate the initial candidate set.
Byte capture and metadata coverage have independent completeness flags.

## Files Changed

- `src/cer_pool_snapshot.cpp`: V3 entry, metadata capability probe, V2 collector
  sidecar schema describing the V3 snapshot contract, and metadata-aware status
  messages and completeness handling.
- `src/cer_pool_snapshot_loader.cpp`: forward the V3 ABI to the compiled DLL.
- `src/Build-CerPoolSnapshot.ps1`: require a metadata-capable SDK and record CLI
  version, required native operation and snapshot version in the build receipt.
- `tests/fixtures/cer_pool_target.py`: controlled guard/reserved boundary cases
  and distinct region/allocation bases and protections.
- `tests/test_cer_pool_snapshot.py`: compare saved metadata to a read-only Win32
  oracle; exercise cross-region windows, the full default process scan and V3
  DLL/build provenance.
- `docs/cer_initial_pool_snapshot.md`: v0.6.1 build/use instructions, validity
  semantics, offline region joins and limitations.
- `reports/2026-12-04/cer-v061-region-sampling-validation.md`: this report.

Generated DLLs, native caches, test snapshots and runtime receipts remain under
ignored `reports/2026-12-04/cer-pool-*/` directories. No generated runtime data
is part of the source change. The existing PowerShell launcher works unchanged
with v0.6.1's native `dll run` command.

## Suggested Commit Message

`feat(mvp0): capture native region metadata with CER v0.6.1`

## Version Tag Recommendation

No new version tag recommended. This validates one collector and its dependency
contract, rather than a repository-wide release milestone.

## Validation

### Build provenance

The configured CLI is
`D:\Projects\cheat-engine-in-rust\target\dist\cer\cer.exe`, which reports
`cer 0.6.1`. Its distribution build receipt identifies source revision
`ea31ca8af320b88d0f22978e12dd37b1bbef6c74`.

| Artifact | SHA-256 |
| --- | --- |
| CER v0.6.1 executable | `A43BAF13E074EDBCD8F05E991B655BF3AFC4B890F2935DD1958CB1DCD2525EEC` |
| Packaged `sdk/cer.hpp` | `292BBAB263AEAF46E3A60D854ABB426588DC2FDFAF29D8F8BA86728381DBC1BB` |
| Collector C++ source | `813171399C1DFF5D52F7E429D907EBABEBBF5424422676F4D608AF2BC9B14214` |
| Compiled collector DLL | `D80BBF7E381208E137FD4597699D590749F44B5CE09165EEB0BD143FAC189DBD` |

The generated DLL is
`reports/2026-12-04/cer-pool-dll/cer_pool_snapshot.dll`; its adjacent `build.json`
contains the paths, hashes, build time and compiler. MSVC 14.44.35207 built it
with `/LD /std:c++17 /EHsc /W4 /WX /O2 /MT /utf-8 /MACHINE:X64`. The build passed
with warnings treated as errors. Tests verified x64 PE/DLL flags, ABI version 3,
exported entry points, and the source/SDK/CLI/DLL hashes.

### Native acceptance

All targets were disposable processes created by the test harness. Production
collection uses CER only; `VirtualQueryEx` is an independent read-only test
oracle and is not a fallback collection path.

- Full suite: **32 passed in 84.71 seconds**. Ten capture scenarios each ran
  through the source, native DLL and compatibility entries; the remaining
  tests covered DLL/build provenance and the PowerShell launcher with a Unicode
  path. Evidence: `cer-pool-tests-v061-01/junit.xml`.
- Added whole-process/default-range test plus strengthened build receipt test:
  **2 passed, 31 deselected in 2.03 seconds**. This is **33 distinct passing
  cases** across the two runs, with the receipt case repeated. Evidence:
  `cer-pool-tests-v061-01/junit-full.xml` and
  `cer-pool-tests-v061-full-01/`.
- The bounded fixture retained all **9,001 unaligned candidates**, exceeding
  the 8,192-address paging boundary. The address index, snapshot selection and
  original `(address,f32)` scan observations agreed exactly.
- The native DLL's normal capture contained one full 128 KiB region with
  `state=0x1000`, `protect=0x04`, `type=0x20000`, `valid_fields=31`. Allocation
  base differed from region base; `allocation_protect=0x01` differed from
  current protection. All valid fields matched the independent native query.
- Cross-region windows retained both full regions. `PAGE_GUARD` preserved the
  raw `0x104` protection without consuming the guard. Reserved spans preserved
  `state=0x2000`, `valid_fields=29`, excluding undefined current protection.
  No-access, guard and reserved cases retained the candidate and annotation
  while reporting `capture_complete=false`, `region_metadata_complete=true`
  and overall `complete=false`.
- The default whole-process scan saved **27,017 candidates** in this run,
  including all 9,004 known fixture candidates. Initial and captured counts
  and selection addresses agreed. Discovery and region metadata were complete;
  deliberate inaccessible boundaries made byte capture incomplete. Additional
  matches belong to the fixture process's runtime and are expected to vary.
- Both CER's CLI verifier and the packaged Python reader accepted the normal
  datasets. The Python reader also verified incomplete datasets and joined
  all candidate windows to the expected native regions.
- Existing behavior remained covered: 256/256 defaults, runtime overrides,
  invalid truth reprompt, out-of-pool truth without insertion, EOF with a pending
  label, zero candidates, existing-output rejection and isolated-mode rejection.
- Scoped `git diff --check` passed. Files follow the repository layout, and
  generated build/capture/test artifacts are ignored.

## Notes

Region metadata is stored in the published frame's `frame.json`, reached via
`windows.cersnap/manifest.json`. `region-capability.json` contains only the
empty-range capability probe, not the sampled regions. Consume `win32` fields
only when their `valid_fields` bits are set. Invalid raw fields and invalid
payload bytes must not become observed zero features.

The CLI's existing 16 MiB persisted metadata limit remains. A case that exceeds
it fails publication rather than silently dropping candidates or regions.
Captures are live observations with separate scan, metadata and byte-read times;
they are not atomic process snapshots. These integration tests cover x64
targets. WOW64 targets and a user-selected application were not tested here.

The delivered DLL uses the static MSVC runtime and needs no compiler for native
`dll run`. Rebuilding or using a C++ compatibility entry requires MSVC. Use the
v0.6.1 packaged SDK and Python reader when building and analyzing this dataset.
