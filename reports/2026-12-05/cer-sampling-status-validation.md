# CER sampling status and failure-policy validation

Date: 2026-12-05 (Asia/Shanghai)

Branch: `codex/cer-initial-pool-dll`

## Change Summary

The collector now separates execution failures from discovery coverage, window
byte availability, native region coverage, annotation/recall and scalar changes.
It continues to scan all configured `f32=100` matches, retain the initial pool
and capture fixed candidate windows with runtime-configurable 256/256 defaults.

Published partial datasets now return success. The three completeness flags
remain explicit and independent in `capture.json` (`cer-initial-pool/v3`).
`eligible_for_complete_pool_evaluation=false` prevents partial discovery from
being represented as complete candidate coverage. Missing annotation, zero
matches and truth outside the pool do not modify capture completeness.

Hard errors stop the operation and record `FAILED` with an explicit error in
`operation.json`. Invalid parameters and address arithmetic overflow fail
immediately. The collector invokes the running CER executable's offline verifier,
compares process identity with retained scan provenance, checks every pool/index,
selection and discovery address, and flushes files before atomic publication.
Previously published results are retained after subsequent failures.

Every candidate also receives a streamed `value-observations.jsonl` record with
original and captured raw f32 bytes, validity, observation intervals and a
`changed`, `unchanged` or `unknown` status. All comparisons use saved files;
there is no additional target-memory read. A changed value does not imply
incomplete capture. Unreadable scalar bytes produce unknown change status.

## Files Changed

- Modified `src/cer_pool_snapshot.cpp`: independent states, hard-error checks,
  durable pool publication, saved-data verification and value observations.
- Modified `src/Invoke-CerPoolSnapshot.ps1`: report nonzero exits as execution
  failures rather than conflating them with incomplete or unlabeled datasets.
- Modified `src/Build-CerPoolSnapshot.ps1`: dependency provenance and a ZIP
  containing the DLL, build receipt and required parser license.
- Modified `tests/test_cer_pool_snapshot.py`: revised success/failure assertions,
  independent-state cases, failure preservation, observations and package checks.
- Added `tests/fixtures/cer_pool_fault_driver.cpp`: test-only callback wrapper
  for deterministic failures and changes against the owned disposable target.
- Modified `docs/cer_initial_pool_snapshot.md`: updated status matrix, schema,
  validation, observation and annotation contracts, and current artifact paths.
- Added `src/vendor/nlohmann/json.hpp`: unmodified v3.12.0 header; exact upstream
  release SHA-256 verified before use.
- Added `src/vendor/nlohmann/LICENSE.MIT`: upstream MIT license.
- Added `src/vendor/nlohmann/README.md`: pinned source and checksum provenance.
- Added `src/vendor/nlohmann/.gitattributes`: preserve exact upstream bytes and
  upstream whitespace without changing repository-wide Git settings.
- Added this validation report.

Generated binaries, ZIPs, native caches, datasets and runtime receipts remain
under ignored `reports/2026-12-05/cer-pool-*/` directories.

## Suggested Commit Message

`fix(mvp0): separate collection failures from sampling completeness`

## Version Tag Recommendation

No new version tag recommended. This is a collector behavior and data-contract
correction, not a repository-wide release milestone.

## Validation

### Test results

- Initial direct-DLL smoke checks: **3 passed** for a complete pool, missing
  annotation at EOF, and an unreadable window.
- Main native suite: **59 passed in 320.77 seconds**. Source, direct DLL and
  compatibility entries covered normal collection, invalid configuration and
  truth, address overflow, all supported label outcomes, zero matches,
  no-access/guard/reserved boundaries, defaults and whole-process scanning.
- Final package and cross-block scalar checks: **2 passed, 58 deselected in
  5.19 seconds**. The package case was repeated after adding ZIP validation;
  the cross-block case was new, for **60 distinct passing cases** overall.
- JUnit receipts are under `cer-pool-validation/`. Full datasets are under
  `cer-pool-tests-status-01/`; final package/cross-block evidence is under
  `cer-pool-tests-package-01/`.

| Case | Observed result |
| --- | --- |
| Partial initial discovery | Successful publication, `discovery_complete=false`, complete-pool evaluation eligibility false; 9,001 retained candidates |
| Unreadable window bytes | Successful publication, `capture_complete=false`; addresses, readable bytes and masks preserved |
| Native region query gap | Successful publication, `region_metadata_complete=false`, observed/query-error data preserved without inferred attributes |
| Known reserved/free state | Undefined attributes remain excluded by `valid_fields`; no manufactured query error |
| Missing annotation / outside-pool truth / zero hits | Separate label or recall status; completeness unchanged; successful exit |
| One value changes from 100 to 200 | Original 100 and captured 200 preserved; one changed, 9,000 unchanged; all three completeness flags true |
| One captured scalar byte unreadable | One unknown change, 9,000 unchanged; byte completeness false, no false value-change classification |
| Scalar crosses two payload blocks | Four valid bytes reconstructed, two contributing time intervals retained, unchanged value |
| Checksum failure / identity mismatch / index-selection disagreement | Nonzero exit, `FAILED`, no truth prompt, already-published files retained |
| Annotation save fails after validated capture | Operation `FAILED`; original `CAPTURED` record and verified snapshot retained |
| Invalid input / address overflow | Explicit failure and stop, with no retry or fabricated data-quality result |

Fault scenarios are explicitly injected by the test driver. Normal region
boundaries and raw fields are also checked against independent read-only native
Windows queries in the existing fixture tests. Tests never select an existing
user application. Production code has no fault hooks or target-memory writes.

### Final build and package

The final DLL was built with MSVC 14.44.35207, C++17, static runtime, x64 and
`/W4 /WX /O2`. The compiler completed without warnings. The native ABI remains
V3. The exact dependency executable reports `cer 0.6.1`.

| Artifact | Bytes / SHA-256 |
| --- | --- |
| `cer-pool-dll/cer_pool_snapshot.dll` | 570,880 bytes; `C3D364727D423AAF842515AEDB49994B961EC4385A1949ADFE44E7456FE27864` |
| `cer-pool-dll/cer_pool_snapshot.zip` | 272,320 bytes; `035FD9790E363C96096E1C5C9431D58D6EA715D822C190B25CF4ADEB5664418E` |
| Collector source | `0DB1325B35A47A0FE135FD1E31BD5EB575825F76D4DAB47F5AF5EB20915883D6` |
| CER executable | `A43BAF13E074EDBCD8F05E991B655BF3AFC4B890F2935DD1958CB1DCD2525EEC` |
| Packaged SDK header | `292BBAB263AEAF46E3A60D854ABB426588DC2FDFAF29D8F8BA86728381DBC1BB` |
| Pinned JSON header | `AAF127C04CB31C406E5B04A63F1AE89369FCCDE6D8FA7CDDA1ED4F32DFC5DE63` |

The ZIP's DLL, receipt and license bytes were compared to the built files. The
receipt's source, dependency, SDK, executable and DLL hashes were verified.
Scoped whitespace checks passed; generated evidence is ignored by Git.

## Notes

Consumers must migrate to `cer-initial-pool/v3` and `cer-ground-truth/v2`.
`operation.json` describes whether execution succeeded; the three completeness
flags describe sampled data. `complete=false` is not a fatal assertion. The
pool-evaluation flag is about candidate coverage only, not label sufficiency or
analysis-specific feature availability.

Enter/`skip` or EOF at the truth prompt produces a successful unlabeled case;
invalid truth input produces a failed annotation operation while preserving the
validated capture. Before an output directory exists, configuration failures
are reported explicitly in the CLI; filesystem failure may also prevent an
error sidecar, so the console error and nonzero exit remain authoritative.

The collector uses the same public CER verifier through a hidden child process
because the native API has no offline verification callback. It does not attach
that process to a target. The JSON parser is compiled into the DLL; its license
is included in the ZIP. No Python or compiler is needed for native DLL capture.
The upstream release is [nlohmann/json v3.12.0](https://github.com/nlohmann/json/releases/tag/v3.12.0).

Live observation timing and CER's existing 16 MiB frame-metadata limit still
apply. The extra observations are streamed, but require additional disk space
and verification I/O. These tests cover owned x64 targets, not WOW64 or a
user-selected application.
