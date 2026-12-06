# ID1 v2.1.0 candidate-003 validation

Status: validated for release. This candidate supersedes
[candidate-002](../candidate-002/VALIDATION.md) and is selected for
[v2.1.0](https://github.com/k-undurkhaan-2/Chrome_Project/releases/tag/v2.1.0).
Validated at UTC: `2026-12-06T18:28:37.606487+00:00`.
Source: [`eddb0a257191da196f9d32ad64fd512ec8f64515`](https://github.com/k-undurkhaan-2/Chrome_Project/commit/eddb0a257191da196f9d32ad64fd512ec8f64515),
with a verified GPG signature. Both packages were built from a clean export of
this exact source. The v2.1.0 signed tag identifies this source commit; the
subsequent evidence commit contains only these three candidate records.

## Automated results

| Suite | Passed | Failed | Errors | Skipped |
| --- | ---: | ---: | ---: | ---: |
| Packaging, CT lifecycle, Lua/C++ models and parity, ABI faults | 270 | 0 | 0 | 0 |
| Real CER v0.6.2 isolated integration | 15 | 0 | 0 | 0 |

Driver, Lua reference, source commit and final ZIP paths were supplied
explicitly. These results come from this candidate's fresh test run.

- Real CE 7.6 / Lua 5.3 smoke passed with 2101 candidates from a directory
  containing spaces and Chinese characters. All 2101 received context
  refinement; two verified writes included one decrease-triggered rewrite.
  Unreadable memory stopped the session, with no subsequent writes. The
  delivered CT remained byte-identical.
- The extracted C++ DLL and launcher passed owned-target isolated integration,
  including Start/Status/Stop and fault handling. This run used CER v0.6.2;
  v0.6.1 compatibility remains covered by the previously documented tests.
- Both ZIPs passed integrity, exact file-list, source/version/model provenance,
  input/output hash and five embedded-module identity checks. Public configs
  contain PID 0, search 100, write 1250, interval 100 ms and timeout 120000 ms.
- Nonempty output, missing configuration and unavailable table-directory
  rejection passed. Private config and the local CT were unchanged. Tests
  modified disposable configuration copies; the delivery ZIPs remained intact.
- The DLL is x64, exports both ABI V3 entries, reports file/product version
  2.1.0, has no prerelease flag and imports only KERNEL32.dll.
- Frozen runtime, scoring, model and default-config sources remain unchanged
  from the accepted baseline. The root README retains the project overview
  and feature index; package guides and release notes use publication wording.
- Documentation links, the candidate file whitelist and canonical Release
  rendering were checked. No CI workflow is configured in this source tree.

## Manual acceptance and limits

C++ intended-application manual acceptance was reported by the user on
2026-12-07. No additional cases or measurements are inferred. Lua
intended-application manual acceptance remains pending. Automated smoke and
static parity are separate evidence and do not establish arbitrary-application
accuracy. Lua 5.4 regression coverage does not broaden native CE 7.6 / Lua 5.3
support. Publication does not change these acceptance statements.

## Artifacts and provenance

[manifest.json](manifest.json) records model provenance, tool versions, exact
package file lists and hashes. [SHA256SUMS.txt](SHA256SUMS.txt) is the checksum
list delivered with the two ZIPs. Binaries and raw diagnostics stay outside Git;
this record contains no machine paths, process IDs or addresses.

```text
00bb7ca0625cc7ab8573d497b911e72ba0bf6a42c68eb84beac371be1d43da86  armedforces-io-v2.1.0-cpp-id1-win-x64.zip
07157de7465bde0525f07ed1f43a8c6527cc058fc430a44e12a79284a09e12df  armedforces-io-v2.1.0-ct-id1-ce76-lua53.zip
```
