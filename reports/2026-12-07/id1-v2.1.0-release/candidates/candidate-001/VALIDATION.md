# ID1 v2.1.0 candidate-001 validation

Status: validated, not published. Historical candidate, superseded by [candidate-002](../candidate-002/VALIDATION.md).
Validated at UTC: `2026-12-06T17:42:09.883843+00:00`.
Source: [`7e15d745521f95012c6867fc6622d390e3fdcbc8`](https://github.com/k-undurkhaan-2/Chrome_Project/commit/7e15d745521f95012c6867fc6622d390e3fdcbc8), with a verified GPG signature.
Both packages were built from a clean export of this source commit.

This record was curated from the retained earlier audit and verified ZIPs. Its test results describe that earlier run; they were not rerun for this record.

## Automated results

| Suite | Passed | Failed | Errors | Skipped |
| --- | ---: | ---: | ---: | ---: |
| regressions | 270 | 0 | 0 | 0 |
| native | 15 | 0 | 0 | 0 |

- Regression coverage includes packaging, CT lifecycle, frozen Lua/C++ models,
  context refinement, parity and ABI faults. Driver and reference paths were
  set explicitly; no required checks were skipped.
- Real CER v0.6.2 isolated integration used the extracted DLL and launcher with
  owned disposable targets. This run did not retest CER v0.6.1.
- Real CE 7.6 / Lua 5.3 smoke passed from a directory containing spaces and
  Chinese characters: all 2101 candidates received context refinement; two
  verified writes included one decrease-triggered rewrite. An unreadable value
  stopped the session, with no later writes. The delivered CT stayed identical.
- Both ZIPs passed integrity and exact-file-list checks. Configs matched the
  public examples: PID 0, search 100, write 1250, interval 100 ms, timeout
  120000 ms. Missing config and unavailable table-directory failures, nonempty
  output rejection, source/output hashes and all five embedded modules passed.
- The DLL is x64, exports both ABI V3 entries, reports file/product version
  2.1.0, has no prerelease flag and imports only KERNEL32.dll.
- Frozen ranking/runtime sources and default configurations match the accepted
  baseline. Original private config/local CT and delivery ZIP hashes remained
  unchanged. Test configuration changes stayed in disposable copies.

## Manual acceptance and limits

C++ intended-application manual acceptance was reported by the user on
2026-12-07. No additional scenarios or measurements are inferred. Lua
intended-application manual acceptance is pending. Automated smoke and static
parity do not extend that acceptance or establish arbitrary-application accuracy.
Lua 5.4 regression coverage does not broaden native CE 7.6 / Lua 5.3 support.

## Artifacts and provenance

[manifest.json](manifest.json) records model provenance, tool versions, exact
package file lists and hashes. [SHA256SUMS.txt](SHA256SUMS.txt) is the same
checksum list delivered with the two ZIPs. Binaries and raw diagnostics remain
outside Git; this record contains no machine paths, process IDs or addresses.
The evidence commit is distinct from the source commit. A later release tag
must identify the selected source commit, not the evidence commit.

```text
3bbdfd7814f6255d31be2d688418bbb9dfd3fb7ac2dc4265b1a70474730f43d4  armedforces-io-v2.1.0-cpp-id1-win-x64.zip
3747da8d94fb456ba0b2e7ef84ab3597d4db51311ae6f280b65f939db3059f3f  armedforces-io-v2.1.0-ct-id1-ce76-lua53.zip
```
