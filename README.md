# armedforces.io-v2

An experimental candidate-ranking and evaluation project for algorithm research
with explicitly authorized, operator-owned datasets and environments. Lua
modules evaluate candidate structure, rank candidates, and produce reports.
The C++ ID1 implementation runs through CER and maintains a selected Float32
value. Python and PowerShell tools support case recording, builds, and analysis
of existing logs. The default branch is `armedforces.io-v2`.

## Features

- Native C++ ID1 attachment, full-pool screening, automatic Float32 writes, and
  Start/Status/Stop through CER isolated mode.
- Native CE 7.6 / Lua 5.3 ID1 v2.1.0, with the same frozen two-stage ranking
  algorithm and an embedded Start/Status/Stop Cheat Table.
- C++ initial-pool and candidate-window capture, callable as a CER source script
  or a precompiled DLL, with independent capture and annotation status.
- Candidate scoring, ranking, confidence, and recommendations through the
  existing collector and report modules.
- Offline evaluation of supplied finite record populations, with explicit
  bounded and full-population modes, coverage counts, and deterministic ordering.
- Case intake, session records, case-library summaries, and baseline comparisons.
- Log classification, transaction-history inspection, and guarded report,
  manifest, and directory-bundle exports.
- Offline regressions for scoring, collector interfaces, screening, case/log
  tooling, and the existing research workflow's safety boundaries.

Historical bounded reports describe the candidates evaluated in that run. They
do not establish coverage of an entire population. Offline full mode evaluates
every distinct eligible record supplied by the caller; it does not establish
that the supplied records represent a complete external environment.

## Choose an execution path

| Task | Entry point | Host and behavior |
| --- | --- | --- |
| Score supplied records offline | `src/mvp0_offline_scoring.lua` or the collector's offline overload | Lua 5.3/5.4; reads supplied tables |
| Run the existing Lua research batch | `src/execute_module-v5.2.0_batch.lua` | Cheat Engine Lua Engine; uses the selected process and current scan results |
| Run native ID1 | `src/Build-CerId1.ps1`, then `Invoke-CerId1.ps1` | CER `isolated` companion; selects, writes, and monitors one address |
| Run Lua ID1 v2.1.0 | `src/prepare_ce_mvp.py`, then `src/ce_mvp.local.CT` | Native CE 7.6 / Lua 5.3; full-pool frozen prediction, context refinement, write and monitor |
| Capture a complete initial pool | `src/cer_pool_snapshot.cpp` or `cer_pool_snapshot.dll` | CER foreground `inproc` execution; reads target memory and prompts for capture settings |

Lua source runs in its Lua host without a DLL build. CER's `cpp` command
compiles and caches a C++ source script before invoking it; `dll run` invokes an
already compiled CER ABI DLL without a compiler. The interactive collector and
ID1 use different host modes; keep the explicit modes in the examples below.

## Requirements

- Python 3.10 or later for the Python tooling; `pytest` for regressions.
- Lua 5.3 and 5.4 through `lupa` for the offline scoring tests. The Lua API can
  also be called directly from a compatible standalone interpreter.
- Windows and PowerShell for the session scripts and Windows-specific workflow
  regressions. The separate manual CE research workflow uses Windows x64 and
  Cheat Engine 7.6 with Lua 5.3; offline scoring does not require CE.
- Native C++ paths: Windows x64 and a complete CER distribution with its matching
  `sdk/cer.hpp`. ID1 also requires `cer-script-host.exe` beside `cer.exe` and is
  validated with CER v0.6.1/v0.6.2. The collector requires the `regions-query`
  capability introduced in v0.6.1.
- C++ compilation: Visual Studio MSVC x64 C++ Build Tools and Windows SDK.
  The build scripts locate MSVC with `vswhere` and initialize it automatically.
  Running a prebuilt DLL requires CER, but no compiler, Python, or Lua installation.

The CE batch runner retains its existing local-path assumptions. See the
[research workflow guide](docs/execute_module_workflow.md) for configuration and
authorization requirements before using that workflow.

## Getting started

From the repository root, create and activate a Python virtual environment.
For example, in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[test]" lupa
python -m pytest -q tests/test_offline_full_population.py tests/test_offline_collector_interface.py
python -m armedforces_tool --help
```

These tests use artificial records and no live target. Passing them checks the
offline contracts, not real-environment effectiveness. The
[offline scoring guide](docs/algorithm_a_offline_scoring.md) contains the Lua API,
record format, runnable example, and result semantics. For existing case and log
data, start with the [Python tooling guide](docs/python_tooling_operator_guide.md).

## Lua execution

### Offline Lua API

Save this example as `reports/YYYY-MM-DD/offline-example.lua`, replacing the
date with an actual directory. It uses one artificial record and prints its
completed ranking:

```lua
local collector = assert(loadfile('src/mvp0_foundlist_collector.lua'))()
local function load_module(name, env)
  assert(name == 'mvp0_offline_scoring.lua'
    or name == 'mvp0_candidate_report.lua' or name == 'mvp0_foundlist_collector.lua')
  return assert(loadfile('src/' .. name, 't', env))()
end
local records = {{
  addr=0x100128, mapped=true, protect=4,
  memory={
    [0x100108]=0x10011200, [0x100118]=0x10013800, [0x100120]=0x10042100,
    [0x100128]=0x42C80000, [0x100158]=0x10060000,
    [0x100168]=0x10025600, [0x100170]=0x10028400, [0x100178]=0x10086300,
  },
}}
local completed = collector.run({
  population_mode='full', target_value_pattern=0x42C80000, target_value_float=100.0,
}, {records=records, load_module=load_module})
assert(completed.completed and completed.population_complete)
assert(completed.counts.fully_scored == 1 and completed.counts.ranked == 1)
print(completed.status, completed.counts.fully_scored, completed.counts.ranked)
print(completed.result.report_text)
```

From the repository root, run `lua reports/YYYY-MM-DD/offline-example.lua`,
using the directory chosen above and a Lua 5.3/5.4 executable on `PATH`.
Installing `lupa` supports the Python-hosted tests; it does not install a `lua`
shell command. Running the module file alone only loads its API: call `run(...)`
with records as shown above. Full mode covers the supplied eligible population;
it does not discover a live process's candidate pool.

### Cheat Engine Lua batch

The retained batch runner expects the checkout at `D:\armedforces.io-v2`.
Its module, configuration, and log paths are fixed near the top of the script;
changing only the outer `dofile` path does not redirect those internal paths.
The workflow tools also check the expected project root.

For a first run, copy `src/run_case_config.example.lua` to the ignored
`src/run_case_config.local.lua` if it does not exist. Set the case identifier and
current-session known address as described in the
[detect-only workflow](docs/execute_module_workflow.md#detect-only-workflow).
Then run these commands in PowerShell from that checkout:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\src\test_session_tool.ps1 safe-reset -TargetValueFloat 100.0
powershell -NoProfile -ExecutionPolicy Bypass -File .\src\test_session_tool.ps1 doctor
powershell -NoProfile -ExecutionPolicy Bypass -File .\src\test_session_tool.ps1 plan
```

`safe-reset` changes local configuration to disable execution; it does not restore
target memory. Review a `SAFE`, `detect_only` plan, attach Cheat Engine to the
intended process, and prepare the matching Float scan results (100.0 for these
defaults). In Cheat Engine's Lua Engine window, execute:

```lua
dofile([[D:\armedforces.io-v2\src\execute_module-v5.2.0_batch.lua]])
```

The runner loads its Lua modules and writes batch reports to `log/auto_output/`.
It requires CE's process-memory and scan APIs; the live entry cannot run in a
standalone Lua interpreter. The PowerShell preparation commands do not launch
CE. See the workflow guide for case/session bookkeeping and guarded write/restore
steps. The native `ce_mvp.lua` ID1 entry and its frozen model modules are supplied
separately from the research batch entry; see the v2.1.0 instructions below.

## Native CE 7.6 / Lua 5.3 ID1 v2.1.0

The native Lua path ports the current C++ `frozen_choice_context_v1` algorithm.
It preserves full-pool baseline/frozen scoring and refines every candidate within
2.0 points of the first-stage leader using the frozen 260-byte context model.
Failed context reads, changed values, timeout or unresolved final ties stop
before writing. Status reports version, both stage scores and the context count.

```powershell
& .venv/Scripts/python.exe src/prepare_ce_mvp.py
```

Open the generated `src/ce_mvp.local.CT` in CE 7.6 x64. Keep
`ce_mvp_config.local.lua` beside the CT; for a new installation, copy
`src/ce_mvp_config.example.lua` to that name and set `target_pid`. Check ID1 to
start, use ID2 for status, and uncheck ID1 to stop. ID3 displays the chosen Float.
Existing local settings are preserved. The generated CT embeds all Lua modules
and both models, so running it requires neither Python nor CER.

The [native Lua guide](docs/ce_mvp_quickstart.md) describes configuration,
legacy script loading, C++ parity tests and the disposable-target CE smoke.

## Native ID1 with CER (isolated mode)

This branch prepares the **v2.1.0 test package**. It incorporates the frozen
`frozen_choice_context_v1` C++ ranker from `experimental/id1-ranking-20261206`
(`b96abe3`): complete-pool first-stage scoring followed by typed-context
refinement for candidates within 2.0 score points of the leader. Context failures
stop selection before writing. CER attaches to an explicitly selected PID and loads `cer_id1.dll` in the external
`cer-script-host.exe` companion.
The launcher explicitly selects `--mode isolated`; the DLL is not loaded into
the target process. The same DLL passed integration tests with CER v0.6.1 and
v0.6.2 on Windows x64.

Use a complete CER distribution containing `cer.exe`, `cer-script-host.exe`, and
`sdk/cer.hpp`. Building requires the Visual Studio MSVC x64 C++ build tools;
running the resulting package does not require a compiler, Lua, or Python.

### Compile and configure

From the repository root in PowerShell, set the path to your CER installation
and build a package:

```powershell
$cer = 'C:\Tools\cer\cer.exe'
$package = Join-Path (Get-Location) ('reports/{0}/cer-id1-v2.1.0-build' -f (Get-Date -Format 'yyyy-MM-dd'))
.\src\Build-CerId1.ps1 -CerPath $cer -OutputDirectory $package
```

Pass `-SdkDirectory` if the matching SDK is elsewhere. If PowerShell blocks a
local script, use `powershell -NoProfile -ExecutionPolicy Bypass -File .\src\Build-CerId1.ps1`
with the same arguments. This applies to the other local `.ps1` examples too;
no persistent execution policy change is needed. The script compiles `runtime.cpp` and `scoring.cpp`
together as C++17 x64 with `/W4 /WX /O2 /MT /fp:strict`. `runtime.cpp` is not a
standalone single-file `cer cpp` entry.

The output directory contains `armedforces-io-v2.1.0-cpp-id1-win-x64.zip` and its
unpacked files. Edit
`cer_id1.json` beside the DLL before starting if you need different values:

| Configuration | Default |
| --- | --- |
| `target_pid` | `0` until Start records the selected PID |
| `write_enabled` | `true`; setting `false` rejects startup, not a dry-run mode |
| `scan.target_value_float` | `100` |
| `write_value` | `1250` |
| `monitor_interval_ms` | `100` ms |
| `scan_timeout_ms` | `120000` ms |

The package includes `cer_id1.dll`, `cer_id1.json`, `Invoke-CerId1.ps1`,
`build.json`, the native guide, and licenses. Keep the JSON beside the DLL.
`build.json` records the compiler, SDK, source and DLL hashes. Rebuilding an
existing output directory preserves its JSON, so review it before reusing a
package.

### Start, status, and stop

Start the target application, find its PID in Task Manager's Details tab, and
replace `1234` below. In the same PowerShell window used for the build:

```powershell
& (Join-Path $package 'Invoke-CerId1.ps1') -Action Start -TargetProcessId 1234 -CerPath $cer
```

The launcher saves the selected PID, attaches, screens the complete candidate
pool, writes the uniquely selected address, and monitors it for lower values.
Keep this foreground terminal open. Start defaults to a 24-hour invocation
limit, configurable with `-TimeoutMinutes`.

In a second PowerShell window, change to that package directory (or an extracted
copy of `armedforces-io-v2.1.0-cpp-id1-win-x64.zip`) and use the same PID:

```powershell
.\Invoke-CerId1.ps1 -Action Status -TargetProcessId 1234
.\Invoke-CerId1.ps1 -Action Stop -TargetProcessId 1234
```

`version: 2.1.0` and `ranking_model: frozen_choice_context_v1` identify this
test package. `MONITORING`, `running: true`, and `session_active: true` indicate active
maintenance. Stop waits for the writer to finish and does not restore the old
value. Ctrl+C, CLI cancellation, or timeout can terminate the external host
before its final receipt; Status then reports an orphaned running receipt as
`INTERRUPTED` and inactive. The target process remains running.

For an already built package, run its `Invoke-CerId1.ps1` with the same Start
command and your `-CerPath`; rebuilding is unnecessary. Generated DLLs, ZIPs,
private configuration, and status files stay local. See the
[native ID1 guide](docs/cer_id1.md) for direct CER commands, configuration
semantics, and validation details.

### Invoke the DLL directly

With `$cer` and `$package` set as above, first edit the sibling `cer_id1.json`
so `target_pid` is the intended PID (1234 in this example). The direct CER
command does not update that JSON:

```powershell
& $cer --pid 1234 dll run (Join-Path $package 'cer_id1.dll') --mode isolated --timeout-ms 86400000
```

The CLI attachment and JSON PID must agree. `dll run` loads the library and
calls its CER ABI V3 entry; loading the library alone does not start ID1.
Use the packaged launcher in another terminal for Status and orderly Stop.
The scan/ranking deadline in JSON and the overall invocation timeout are
separate. For interactive CER sessions, the native guide also shows
`attach`, background `dll run`, `jobs`, `stop`, and `wait`.

## C++ initial-pool capture: source script or DLL

This read-only collector saves every discovered initial address, candidate
windows, byte validity, and region metadata, then asks for an optional truth
label. Its default scan is exact Float32 100.0 with one-byte alignment.
It does not perform ID1 selection or value maintenance.

### Compile and run a source script through CER

From the repository root, with the MSVC tools and matching CER SDK installed:

```powershell
$cer = 'C:\Tools\cer\cer.exe'
$cache = Join-Path (Get-Location) ('reports/{0}/cer-pool-cache' -f (Get-Date -Format 'yyyy-MM-dd'))
& $cer --pid 1234 cpp .\src\cer_pool_snapshot.cpp --mode inproc --profile release --timeout-ms 7200000 --cache $cache
```

Replace 1234 with the intended PID. CER compiles/caches the source before
invoking it; this path requires a compiler on the execution machine. Keep the
foreground terminal open for the window sizes, alignment, address bounds,
output directory, and final truth-label prompts. Choose a new output directory
under `reports/YYYY-MM-DD/cer-pool-*` for each capture.

### Build once and invoke the DLL

```powershell
$cer = 'C:\Tools\cer\cer.exe'
$poolBuild = Join-Path (Get-Location) ('reports/{0}/cer-pool-dll' -f (Get-Date -Format 'yyyy-MM-dd'))
.\src\Build-CerPoolSnapshot.ps1 -CerPath $cer -OutputDirectory $poolBuild
.\src\Invoke-CerPoolSnapshot.ps1 -CerPath $cer -DllPath (Join-Path $poolBuild 'cer_pool_snapshot.dll') -TargetProcessId 1234
```

The build emits the DLL, `build.json`, and `cer_pool_snapshot.zip`. The equivalent
direct invocation, as an alternative to the last command, is:

```powershell
& $cer --pid 1234 dll run (Join-Path $poolBuild 'cer_pool_snapshot.dll') --mode inproc --timeout-ms 7200000
```

`inproc` runs this interactive collector in the CER process and preserves stdin.
Do not use the collector in the CER REPL, a background job, `--json`, or
`isolated` mode; its prompts require foreground console input. ID1 instead uses
the external `isolated` host shown above. With a prebuilt collector DLL, native
`dll run` needs no compiler. The launcher's older `cpp` compatibility route
compiles `cer_pool_snapshot_loader.cpp`, passes the DLL through
`CER_POOL_SNAPSHOT_DLL`, and still requires MSVC and a capable CER host.

See the [initial-pool capture guide](docs/cer_initial_pool_snapshot.md) for
prompt defaults, capture/annotation status, dataset verification, and offline
reading. Generated captures and compiler caches stay local.

## Validation commands

The offline Lua API is covered by the tests in Getting started. To build the
native ID1 test drivers and run the ABI fault checks from the repository root,
reuse `$cer` and `$package` from the ID1 build section and the Python environment
prepared above:

```powershell
.\src\Build-CerId1.ps1 -CerPath $cer -OutputDirectory $package -BuildTests
$env:ID1_SCORE_DRIVER = Join-Path $package 'id1_score_driver.exe'
$env:ID1_RUNTIME_DRIVER = Join-Path $package 'id1_runtime_driver.exe'
$testOutput = Join-Path (Get-Location) ('reports/{0}/cer-id1-tests-{1}' -f (Get-Date -Format 'yyyy-MM-dd'), (Get-Date -Format 'HHmmssfff'))
python -B -m pytest -q tests/test_id1_runtime.py tests/test_id1_cpp.py --basetemp $testOutput
```

The score-parity suite additionally needs `lupa` and a local directory containing
both `mvp0_candidate_report.lua` and `mvp0_frozen_choice.lua`. Set
`ID1_LUA_REFERENCE_DIR` to that directory to enable it. The frozen reference is
not tracked on this branch, so those optional checks skip in a fresh checkout;
DLL builds and runtime tests do not depend on it. The
[native ID1 guide](docs/cer_id1.md#status-and-validation) documents opt-in real
CER tests using disposable targets. Keep each test run's output in a fresh
dated directory and exclude it from commits.

## Repository structure

| Path | Contents |
| --- | --- |
| `src/id1/` | Native CER ID1 scoring, runtime, and example configuration |
| `src/cer_pool_snapshot*.cpp` | Initial-pool capture and its DLL compatibility entry |
| `src/mvp0_*.lua` | Ranking, collection, offline evaluation, and retained research support |
| `src/execute_module-v5.2.0_batch.lua` | Existing CE research batch runner |
| `src/armedforces_tool/` | Case, log, workflow, and report tooling |
| `src/*.ps1` | Session, configuration, classification, and local utility scripts |
| `tests/` | Offline regressions and their fixtures |
| `docs/` | Research guides, contracts, and relevant historical references |
| `reports/`, `archive/` | Earlier research records and pre-existing legacy snapshots |

Private configuration, case journals, and runtime logs stay local and must not be
committed. Git history preserves retired implementations and their documentation.

## Documentation

- [Native ID1 with CER isolated mode](docs/cer_id1.md)
- [C++ initial-pool source script and DLL capture](docs/cer_initial_pool_snapshot.md)
- [Offline population scoring](docs/algorithm_a_offline_scoring.md)
- [Case collection and batch research workflow](docs/execute_module_workflow.md)
- [Python tooling operator guide](docs/python_tooling_operator_guide.md)
- [Tooling command reference](docs/python_tooling_quick_reference.md)
- [Report export guide](docs/report_export_operator_guide.md)

## Limitations

Real-environment ranking accuracy and performance remain under research and are
not qualified. Historical finite-domain synthetic results do not establish
external validity. A score, confidence label, recommendation, or value match
does not establish semantic correctness or permission to act on a target.

The earlier CE-hosted MVP experiment remains on `archive/ce-native-id1-auto`.
Its [fixed experimental baseline](https://github.com/k-undurkhaan-2/Chrome_Project/tree/c1a96d715f886828200214e1a958141f116a85d9)
is historical; the current native Lua entry is the v2.1.0 port described above.

## Branch lifecycle

`armedforces.io-v2` remains the default branch. Branch prefixes describe their
intended use:

- `feature/`: active implementation intended for integration into the mainline.
- `experimental/`: candidates that still need further evaluation before promotion.
- `release/`: ongoing maintenance of a published release line; tags identify
  fixed release snapshots.
- `archive/`: retained historical implementations and research evidence. Resume
  development from a new working branch. This is a maintenance convention, not
  an automatically enforced branch protection rule.

The 2026-12-06 migration renamed these branches while preserving their existing
commits. The recorded heads identify the migration baseline; maintained branches
can receive subsequent commits.

| Previous branch | Retained branch | Head at migration |
| --- | --- | --- |
| `codex/cer-initial-pool-dll` | `feature/cer-initial-pool-dll` | `ff025be` |
| `codex/id1-ranking-20261206` | `experimental/id1-ranking-20261206` | `b96abe3` |
| `codex/id1-alpha-release` | `release/id1-alpha` | `db9016b` |
| `codex/temp-ce-native-id1-auto` | `archive/ce-native-id1-auto` | `79b28e2` |
| `codex/temp-offline-discrimination-20261127` | `archive/offline-discrimination-20261127` | `49956c9` |
| `codex/id1-cpp-dll` | `archive/id1-cpp-dll` | `b801eb7` |

The remote branches `feature/case-collection-flow` (`2601c92`) and
`codex/experimental-offline-ranking` (`8386e0e`) were retired because both heads
are ancestors of the default branch. Their commits remain in its history.
Historical reports may retain the branch names used at the time; the mapping
above identifies their retained references.

`release/id1-alpha` remains available for patch maintenance. The
`v2.0.0-alpha.1` tag still identifies the published `db9016b` snapshot, and the
migration does not change existing tags or release assets.

## Contributing and authorized use

Follow [AGENTS.md](AGENTS.md): keep source in `src/`, keep generated logs out of
Git, make focused changes, and use descriptive conventional commit messages.
Check the relevant existing regressions when changing research code or tooling.

This non-profit project is for learning and research in explicitly authorized,
operator-owned environments. Unauthorized or unethical use is prohibited.
Configuration and tests do not confer permission to access a third-party
application or game.

Licensed under the [GNU General Public License v3.0](LICENSE).
