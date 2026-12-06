# ID1 development and release workflow

This guide is for maintainers. User-facing changes belong in
[versioned release notes](releases/v2.1.0.md); operating instructions belong in
the [C++ guide](cer_id1.md) and [Lua guide](ce_mvp_quickstart.md), which are copied
into the runtime ZIPs as `README.md`.

## Development setup

Use Windows x64, Python 3.10 or later, MSVC x64 C++ Build Tools and Windows SDK.
Install a complete CER v0.6.1/v0.6.2 distribution with its matching SDK and
`cer-script-host.exe`. Native CT smoke tests require CE 7.6 x64 / Lua 5.3.
Build scripts find MSVC through `vswhere`; neither builder downloads dependencies.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[test]" lupa
python -m armedforces_tool --help
python -m pytest -q tests/test_offline_full_population.py tests/test_offline_collector_interface.py
```

For local CT generation, run `python src/prepare_ce_mvp.py`. It retains the
existing `src/ce_mvp.local.CT` destination and does not modify private config.
Local generation keeps its absolute config-path fallback; release tables
require the opened table's directory and never use that fallback.

For an ordinary development DLL build:

```powershell
$cer = 'C:\Tools\cer\cer.exe'
$output = Join-Path (Get-Location) ('reports/{0}/cer-id1-dev' -f (Get-Date -Format 'yyyy-MM-dd'))
.\src\Build-CerId1.ps1 -CerPath $cer -OutputDirectory $output -BuildTests
```

Development builds retain the test-package marker and prerelease resource flag,
and preserve an existing sibling configuration. `-ScoringOnly` builds just the
score driver. Compiler flags remain C++17 x64 `/W4 /WX /O2 /MT /fp:strict`.
Set `ID1_SCORE_DRIVER`, `ID1_RUNTIME_DRIVER` and `ID1_LUA_REFERENCE_DIR` as shown
below when running the corresponding regressions; otherwise checks can skip.
Both frozen Lua models are tracked under `src/`; no external model checkout is
needed. The separate Python research tool retains its own version.

The legacy **H3-A7 Start** source entry can call `ce_mvp.lua` with `start()` and
no arguments. It loads the baseline/model files beside the saved Lua source and
the current table's sibling config, replacing an inactive cached Alpha API.
Active or failed-cleanup runtimes must be stopped or resolved first. This source
compatibility entry needs the Lua files; the delivered standalone CT embeds them.
The earlier CE-hosted MVP on `archive/ce-native-id1-auto` is historical evidence.

## Source and evidence commits

The v2.1.0 preparation branch is `release/id1-v2.1.0`, based on mainline commit
`0ca3aee554d04343afc37016250cff58e68e7cc9`. Preserve the existing GPG signing
configuration and use HTTPS with gh credentials for pushes.

1. Commit the reviewed source, documentation and build changes. Freeze its full
   SHA as the **source commit S** and build only from a clean export of S.
2. Build and validate both ZIPs. Their `build.json` receipts must identify S.
3. Add the curated candidate records in a separate **evidence commit E**. E may
   contain only release evidence; it does not change the already built ZIPs.
4. Generate the candidate's Release text from S's versioned notes and E's
   manifest. On a later authorized publication, tag **S**, not E or an unchecked
   branch HEAD, and upload the verified assets.

The release branch can therefore end at E while both packages identify S. A
report must not contain its own commit SHA: Git history identifies E. This
avoids changing package hashes just to commit those same hashes. Any change to
source, package documentation or build inputs requires a new source commit and
new candidate. Retain earlier candidates and their assets without overwriting.
Candidate numbers are internal identifiers; `candidate-002` still has product
version `2.1.0` and is not a new prerelease version.

## Storage and retention

```text
reports/YYYY-MM-DD/id1-v2.1.0-release/
  candidates/
    candidate-001/
      VALIDATION.md      # tracked human-readable evidence
      manifest.json      # tracked source, model, asset and test metadata
      SHA256SUMS.txt     # tracked checksum list, also delivered with ZIPs
  runs/
    <run-id>/            # ignored source exports, builds, copies and raw output
      source/
      cpp/
      ct/
      extracted/
      verify/
      artifacts/
```

Only these three candidate filenames are admitted by `.gitignore`. Date,
version and candidate directories must also match the whitelist. Other reports,
logs, binaries, ZIPs, configurations and backups remain ignored, even inside a
candidate directory. Historical run directories such as `012529/` remain where
they were produced; existing `docs/checkpoints/` records are not relocated.

`manifest.json` uses `id1-release-candidate/v1` and records the full source SHA,
version, candidate ID, evidence path, source release-note hash, model provenance,
artifact names/sizes/SHA-256/file lists, tool versions, actual validation totals
and manual-acceptance scope. `VALIDATION.md` explains the results and limitations.
Generate `SHA256SUMS.txt` from that same asset list. Record failures and skips
explicitly; do not copy an earlier candidate's passing counts into a new record.

These records are public repository content. Keep machine installation paths,
PIDs, memory addresses, private configs and raw test output in the ignored run.
Keep large evidence artifacts outside Git; a later Release can link additional
evidence if useful. Reusable tools belong in `src/`, not in tracked reports.

## Build a release candidate

Start with a clean committed checkout. Select a fresh run directory; the release
builders reject nonempty output directories and version mismatches. Both use
only public configuration with PID 0, search 100, write 1250, interval 100 ms,
and scan/ranking timeout 120000 ms.

```powershell
$repository = (Get-Location).Path
if (git status --porcelain) { throw 'Commit or resolve checkout changes first.' }
$commit = (git rev-parse HEAD).Trim() # source commit S; capture before evidence commits
$run = Join-Path $repository ('reports/{0}/id1-v2.1.0-release/runs/{1}' -f (Get-Date -Format 'yyyy-MM-dd'), (Get-Date -Format 'HHmmss'))
if (Test-Path -LiteralPath $run) { throw 'Choose a new run directory.' }
New-Item -ItemType Directory -Path $run | Out-Null
$sourceArchive = Join-Path $run 'source.zip'
$source = Join-Path $run 'source'
git archive --format=zip --output=$sourceArchive $commit
if ($LASTEXITCODE -ne 0) { throw 'Source export failed.' }
Expand-Archive -LiteralPath $sourceArchive -DestinationPath $source
$python = Join-Path $repository '.venv/Scripts/python.exe'
$cer = 'C:\Tools\cer\cer.exe'
$cpp = Join-Path $run 'cpp'
$ct = Join-Path $run 'ct'
& (Join-Path $source 'src/Build-CerId1.ps1') -CerPath $cer -OutputDirectory $cpp -ReleaseVersion 2.1.0 -SourceCommit $commit -BuildTests
& $python (Join-Path $source 'src/prepare_ce_mvp.py') --package-dir $ct --release-version 2.1.0 --source-commit $commit
if ($LASTEXITCODE -ne 0) { throw 'CT package build failed.' }
```

Pass `-SdkDirectory` if the matching SDK is elsewhere. C++ release mode clears
the DLL prerelease flag. Both package file lists are specified in the
[release notes](releases/v2.1.0.md#downloads-and-requirements). Test drivers stay
outside the ZIP. Receipts hash build inputs and shipped files; they do not hash
themselves. The independent ZIP checksum covers the receipt too.

## Validate the actual packages

Extract each ZIP into a separate new directory under `$run/extracted/`, preserving
the original ZIPs. Run tests from `$source`, with explicit paths:

```powershell
$env:ID1_SCORE_DRIVER = Join-Path $cpp 'id1_score_driver.exe'
$env:ID1_RUNTIME_DRIVER = Join-Path $cpp 'id1_runtime_driver.exe'
$env:ID1_LUA_REFERENCE_DIR = Join-Path $source 'src'
$env:ID1_RELEASE_ZIP = Join-Path $cpp 'armedforces-io-v2.1.0-cpp-id1-win-x64.zip'
$env:ID1_RELEASE_SOURCE_COMMIT = $commit
Push-Location -LiteralPath $source
try {
    & $python -B -m pytest -q tests/test_id1_release.py tests/test_ce_mvp_native.py tests/test_id1_lua_context.py tests/test_id1_cpp.py tests/test_id1_context.py tests/test_id1_runtime.py --basetemp "$run/verify/regressions" --junitxml="$run/regressions.xml"
    if ($LASTEXITCODE -ne 0) { throw 'Source regressions failed.' }
    $env:ID1_NATIVE_TESTS = '1'
    $env:ID1_DLL = Join-Path $run 'extracted/cpp/cer_id1.dll'
    $env:CER_EXE = $cer
    & $python -B -m pytest -q tests/test_id1_native.py --basetemp "$run/verify/native" --junitxml="$run/native.xml"
    if ($LASTEXITCODE -ne 0) { throw 'CER integration failed.' }
    & $python tests/ce_mvp_native_smoke.py 2101 --package-dir "$run/extracted/ct" --output-dir "$run/verify/ct moved 中文"
    if ($LASTEXITCODE -ne 0) { throw 'CE smoke failed.' }
} finally { Pop-Location }
```

- Verify ZIP integrity and exact file lists, public config bytes and defaults,
  matching version/source SHA/model provenance, input/output hashes and byte
  identity of all five embedded Lua modules.
- Verify the release DLL's x64 architecture, ABI exports, file/product version
  and cleared prerelease flag. Ordinary builds retain their test flag.
- Check relocated config loading, missing config and unavailable table path.
  Packaging tests cover rejection without reading or overwriting private config.
- The native suite launches owned disposable targets and checks the extracted
  DLL and launcher in CER isolated mode, including faults and Start/Status/Stop.
- The CE driver copies the packaged CT unchanged, modifies only its own config
  copy, and uses a separate trainer. Its 2101 candidates exercise full-band
  context refinement, initial write, decrease/rewrite and unreadable-value stop.
  Verify that no later writes occur and the CT hash remains unchanged.
- Compare ZIP hashes before and after testing. Copy verified assets into the
  run's `artifacts/` directory and generate their checksum file.

Lua 5.4 API-double tests do not broaden native support beyond CE 7.6 / Lua 5.3.
Static Lua/C++ parity compares identical observations, while separate live scans
can observe different changing memory. Controlled tests do not establish
accuracy in an arbitrary application. Preserve the user's C++ manual acceptance
and the pending Lua manual acceptance as separate evidence.

## Record and prepare publication text

Review the three curated candidate files, then commit them as E. Check that the
diff from S to E contains only those evidence files. Keep raw diagnostics local.
Render the Release text from the clean exported source after E is available:

```powershell
$evidenceCommit = (git rev-parse HEAD).Trim()
$candidate = Join-Path $repository 'reports/YYYY-MM-DD/id1-v2.1.0-release/candidates/candidate-002'
& $python (Join-Path $source 'src/prepare_id1_release_notes.py') --candidate-dir $candidate --evidence-commit $evidenceCommit --output "$run/RELEASE_NOTES.md"
```

Replace the candidate path with the actual dated record. The renderer checks
the source note's hash and checksum list, converts relative documentation links
to links pinned to S, and appends evidence links pinned to E. It refuses to
overwrite an existing output. Edit the canonical versioned notes when changing
release prose; do not maintain a separate handwritten release body.

Before publication, review the source commit, candidate evidence, asset hashes
and outstanding manual acceptance. Tag creation, GitHub Release publication
and mainline merging are separate actions requiring their own authorization.
Do not infer publication from a successful candidate build.

## Historical validation

The earlier v2.1.0 test-build validation passed 14 first-stage Lua/C++ parity
tests, 23 frozen context/model tests and 15 native ABI tests. CER v0.6.1 passed
all 15 isolated integration tests; the same DLL and launcher extracted from its
ZIP passed all 15 on v0.6.2. Cases included 2101 ambiguous context-band members,
9001 scanned candidates, a context-selected winner, cancellation, duplicate
starts, monitoring faults and packaged Start/Status/Stop with version checks.

That test build used MSVC C++17 with warnings as errors. CER inspection confirmed
x64, both ABI exports and only KERNEL32.dll imports. File/product versions were
2.1.0 with a prerelease flag. These historical results do not describe a later
release candidate, CER's separate runtime dependencies or application accuracy.
The experimental evaluation used five process groups; its accuracy and timing
measurements are not acceptance results for a new live target.
