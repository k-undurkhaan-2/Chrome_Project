# armedforces.io-v2

ID1 selects a Float32 address using full-pool baseline scoring, frozen choice
prediction and typed-context refinement, then writes and monitors the selected
value. Two delivery paths implement the same frozen `frozen_choice_context_v1`
ranking model: a native Cheat Engine table and a C++ DLL for CER isolated mode.

## Version status

**v2.1.0 is being prepared for release; it is not published yet.** Preparation
takes place on `release/id1-v2.1.0`; `armedforces.io-v2` remains the default branch.
The operator has confirmed that the C++ path passes manual testing and meets the
development expectations. The Lua path's intended-application manual acceptance
is still pending. Automated parity and controlled-target results are recorded
separately and do not extend that manual acceptance.

See the [v2.1.0 release notes and checklist](docs/releases/v2.1.0.md).
The [Releases page](https://github.com/k-undurkhaan-2/Chrome_Project/releases)
currently provides the earlier alpha release; its assets are not v2.1.0.

## Choose a package

| Planned v2.1.0 asset | Use it with | Included entry point |
| --- | --- | --- |
| `armedforces-io-v2.1.0-ct-id1-ce76-lua53.zip` | Windows x64, Cheat Engine 7.6 / Lua 5.3 | `ce_mvp.local.CT` |
| `armedforces-io-v2.1.0-cpp-id1-win-x64.zip` | Windows x64, CER v0.6.1/v0.6.2 with `cer-script-host.exe` | `Invoke-CerId1.ps1` and `cer_id1.dll` |

Install CE or CER separately. The CT embeds all five Lua modules and both frozen
models; running it requires no Python, external Lua files or CER. The prebuilt
C++ DLL requires no compiler, Python or Lua interpreter. Its launcher uses
CER's external `isolated` companion and does not load the DLL into the target.

Each package includes public configuration, a guide, licenses and a `build.json`
receipt with source and output hashes. The C++ package also includes
`algorithm.json` and the nlohmann JSON license. `SHA256SUMS.txt` covers both ZIPs.
Research tooling, the initial-pool collector, test drivers and runtime logs are
outside these runtime packages. GitHub source archives will identify the tagged
repository source when the release is published.

## Requirements

- Both runtime paths target Windows x64 and an explicitly selected numeric PID.
- The CT supports native CE 7.6 x64 / Lua 5.3. Lua 5.4 test coverage does not
  establish support for another CT host or CER's Lua backends.
- The DLL supports CER ABI V3 and `dll run --mode isolated`; use a complete CER
  distribution with `cer-script-host.exe` beside `cer.exe`. CER v0.6.1/v0.6.2
  compatibility has prior controlled-test evidence; each candidate's validation
  record identifies the version actually retested.
- Building the DLL requires MSVC x64 C++ Build Tools, Windows SDK and the SDK
  matching the selected CER installation. Build scripts locate MSVC with
  `vswhere` and initialize it automatically.
- Generating a CT or running Python tooling requires Python 3.10 or later.
  Development tests use `pytest` and `lupa` with Lua 5.3 and Lua 5.4.

## Quick start

Extract the selected package into a writable folder. New packages contain these
public defaults; select the intended PID and review the values before Start:

| Setting | Both v2.1.0 packages |
| --- | ---: |
| Target PID | `0`, requiring explicit selection |
| Search value | `100` |
| Write value | `1250` |
| Monitor interval | `100 ms` |
| Scan and ranking timeout | `120000 ms` |

### Cheat Engine table

1. Edit `target_pid` in `ce_mvp_config.local.lua` beside the extracted CT.
2. Open `ce_mvp.local.CT` in CE 7.6. Loading the table alone does not start ID1.
3. Check **ID1** to attach, scan, rank, write and monitor.
4. Toggle **ID2** to print cached status. **ID3** displays the selected Float.
5. Uncheck **ID1** to stop. Edit the config and start again to select another PID.

The release CT reads only the configuration beside the opened table. Move the
CT and its config together. If CE cannot identify the saved table's directory,
Start reports `CT_PATH_UNAVAILABLE`; open the saved CT through CE before retrying.
The [native Lua guide](docs/ce_mvp_quickstart.md) explains configuration and status.

### C++ DLL with CER

In PowerShell, change to the extracted package folder. Set your CER installation
and replace `1234` with the intended PID:

```powershell
$cer = 'C:\Tools\cer\cer.exe'
.\Invoke-CerId1.ps1 -Action Start -TargetProcessId 1234 -CerPath $cer
```

Keep this foreground terminal open. In a second PowerShell window in the same
package directory, use the same PID:

```powershell
.\Invoke-CerId1.ps1 -Action Status -TargetProcessId 1234
.\Invoke-CerId1.ps1 -Action Stop -TargetProcessId 1234
```

The launcher saves the PID in `cer_id1.json`. `version: 2.1.0`,
`ranking_model: frozen_choice_context_v1`, `state: MONITORING`, and an active
session identify a running v2.1.0 invocation. Status and Stop use the existing
session and do not require `-CerPath`.

If local script execution is blocked, use `powershell -NoProfile
-ExecutionPolicy Bypass -File .\Invoke-CerId1.ps1` with the same arguments.
This does not change the persistent execution policy. See the
[native C++ guide](docs/cer_id1.md) for configuration and direct CER invocation.

### Stopping and failures

Stop ends maintenance without restoring the previous value. A new Start rereads
configuration and performs a new scan. Ambiguous rankings, incomplete context
reads, changed candidate values or timeouts stop selection before writing.
Monitoring stops on unreadable/nonfinite values, write failures or failed
readback; it does not automatically reattach, rescan or select a replacement.

Prefer the C++ launcher's Stop action for an orderly receipt. Ctrl+C or a CER
timeout can terminate the external companion before a final receipt; Status
then identifies an orphaned receipt as `INTERRUPTED` and inactive.

## Upgrade from v2.0.0-alpha.1

Stop the old session, extract v2.1.0 into a separate folder, and retain your
existing configuration. Review it against the new example and update the PID.
Do not overwrite a private config simply by extracting new default files over it.

The Lua alpha package defaulted to a write value of **125** and a **1000 ms**
interval. New v2.1.0 configurations use **1250** and **100 ms**, matching C++.
Existing configurations are not migrated automatically and keep their values.

v2.1.0 adds frozen typed-context refinement for every candidate within 2.0
first-stage score points of the leader. Both packages retain complete-pool
first-stage scoring. The models remain frozen; no runtime training occurs.
Release scope, package contents and acceptance status are detailed in the
[release notes](docs/releases/v2.1.0.md).

## Development and research

From the repository root, prepare the Python environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[test]" lupa
python -m armedforces_tool --help
python -m pytest -q tests/test_offline_full_population.py tests/test_offline_collector_interface.py
```

To generate a local CT, run `python src/prepare_ce_mvp.py`. This retains the
existing `src/ce_mvp.local.CT` output and local configuration; it does not create
a release ZIP. For a local C++ build, run:

```powershell
$cer = 'C:\Tools\cer\cer.exe'
$output = Join-Path (Get-Location) ('reports/{0}/cer-id1-v2.1.0-build' -f (Get-Date -Format 'yyyy-MM-dd'))
.\src\Build-CerId1.ps1 -CerPath $cer -OutputDirectory $output -BuildTests
$env:ID1_SCORE_DRIVER = Join-Path $output 'id1_score_driver.exe'
$env:ID1_RUNTIME_DRIVER = Join-Path $output 'id1_runtime_driver.exe'
$env:ID1_LUA_REFERENCE_DIR = Join-Path (Get-Location) 'src'
python -B -m pytest -q tests/test_id1_cpp.py tests/test_id1_context.py tests/test_id1_runtime.py tests/test_ce_mvp_native.py tests/test_id1_lua_context.py
```

Both frozen Lua models are tracked in this repository. The parity checks need
`lupa` and a compiled score driver; they do not need an external model checkout.
The [release build procedure](docs/releases/v2.1.0.md#build-a-release-candidate)
uses clean source exports and separate empty output directories. Ordinary C++
builds remain marked as test builds; release mode sets the final version resource.

| Workflow | Guide |
| --- | --- |
| Native Lua configuration, rebuilds and CE smoke | [Lua ID1](docs/ce_mvp_quickstart.md) |
| C++ configuration, ABI and isolated tests | [C++ ID1](docs/cer_id1.md) |
| Initial-pool source script and DLL capture | [Pool capture](docs/cer_initial_pool_snapshot.md) |
| Score supplied populations offline | [Offline scoring](docs/algorithm_a_offline_scoring.md) |
| Case collection and retained CE batch runner | [Research workflow](docs/execute_module_workflow.md) |
| Case, log and workflow analysis | [Python tooling](docs/python_tooling_operator_guide.md) |
| Tool commands and report export | [Command reference](docs/python_tooling_quick_reference.md), [report export](docs/report_export_operator_guide.md) |

Active source lives in `src/`, guides in `docs/`, regressions in `tests/`, and
generated outputs in dated `reports/` folders. Legacy records remain in
`archive/` and `history/`. Private configs, journals, status files and runtime
logs stay local. Offline full mode covers the eligible records supplied by its
caller; it does not establish coverage of an external environment.

The default branch is `armedforces.io-v2`. `feature/` holds active development,
`experimental/` holds work awaiting evaluation, `release/` holds release
preparation or maintenance, and `archive/` retains historical work. Tags identify
fixed release snapshots. This naming convention does not enforce branch protection.

## Contributing and authorized use

Follow [AGENTS.md](AGENTS.md): keep source and outputs in their designated
directories, use focused conventional commits, and validate affected behavior.
The earlier CE-hosted MVP remains on `archive/ce-native-id1-auto`; its results
are historical and do not describe the current v2.1.0 native entry.

This non-profit project is for learning and research in explicitly authorized,
operator-owned environments. Configuration and tests do not confer permission
to access a third-party application or game. Controlled tests and a score do
not establish accuracy in an arbitrary application.

Licensed under the [GNU General Public License v3.0](LICENSE).
