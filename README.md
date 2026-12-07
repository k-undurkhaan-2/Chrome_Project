# armedforces.io-v2

An experimental candidate-ranking and evaluation project for algorithm research
with explicitly authorized, operator-owned datasets and environments. Lua
modules evaluate candidate structure, rank candidates, and produce reports.
Python and PowerShell tools support case recording, builds, and analysis of
existing logs. ID1 is one module within this project, with native CE Lua and
C++/CER implementations for selecting and maintaining a Float32 value.

## Features

- [Native C++ ID1](docs/cer_id1.md): attachment, full-pool screening, Float32
  writes, and Start/Status/Stop through CER isolated mode.
- [Native CE Lua ID1](docs/ce_mvp_quickstart.md): the same frozen ranking
  algorithm in a standalone Cheat Table with embedded runtime modules.
- [Initial-pool and candidate-window capture](docs/cer_initial_pool_snapshot.md)
  through a CER source script or precompiled DLL, with optional annotation.
- Candidate scoring, ranking, confidence, and recommendations through the
  [collector](src/mvp0_foundlist_collector.lua) and
  [report modules](src/mvp0_candidate_report.lua).
- [Offline population evaluation](docs/algorithm_a_offline_scoring.md) with
  bounded and full-population modes, coverage counts, and deterministic ordering.
- [Case and session tooling](docs/execute_module_workflow.md) for intake,
  case-library summaries, and baseline comparisons.
- [Log analysis](docs/python_tooling_operator_guide.md), transaction-history
  inspection, and [report, manifest, and bundle exports](docs/report_export_operator_guide.md).
- [Regression suites](tests/) for scoring, collection, case/log tooling, and
  the existing research workflow's safety boundaries.

## ID1 runtime options

| Runtime | Requirements | Entry point | Guide |
| --- | --- | --- | --- |
| Native Cheat Engine table | Windows x64, CE 7.6 / Lua 5.3 | `ce_mvp.local.CT` | [Lua ID1](docs/ce_mvp_quickstart.md) |
| C++ DLL for CER | Windows x64, CER v0.6.1/v0.6.2 with `cer-script-host.exe`, isolated mode | `Invoke-CerId1.ps1` | [C++ ID1](docs/cer_id1.md) |

Install CE or CER separately. The CT embeds its five Lua modules and frozen
models; no Python, external Lua files or CER are needed to run it. The prebuilt
C++ DLL needs no compiler or Lua interpreter. CER runs it in an external
companion process.

## ID1 quick start

Extract the chosen package into a writable folder and review its public
configuration before selecting the intended PID. Keep an existing configuration
when upgrading; follow the version-specific [upgrade notes](docs/releases/v2.1.0.md#configuration-and-upgrade).

For the Lua package:

1. Set `target_pid` in `ce_mvp_config.local.lua` beside the CT.
2. Open `ce_mvp.local.CT` in CE 7.6 and check **ID1** to start.
3. Toggle **ID2** for status; **ID3** displays the selected Float.
4. Uncheck **ID1** to stop.

For the C++ package, run PowerShell in the extracted folder. Replace the CER
path and PID with your own values:

```powershell
$cer = 'C:\Tools\cer\cer.exe'
.\Invoke-CerId1.ps1 -Action Start -TargetProcessId 1234 -CerPath $cer
```

Keep that terminal open. In a second terminal in the same folder:

```powershell
.\Invoke-CerId1.ps1 -Action Status -TargetProcessId 1234
.\Invoke-CerId1.ps1 -Action Stop -TargetProcessId 1234
```

Stop ends maintenance without restoring the previous value. See the chosen
runtime's guide for configuration, path requirements and failure handling.

## Development and research

| Workflow | Documentation |
| --- | --- |
| Local builds, test setup, release candidates and validation records | [Release and development workflow](docs/release-process.md) |
| Initial-pool source script and DLL capture | [Pool capture](docs/cer_initial_pool_snapshot.md) |
| Score supplied populations offline | [Offline scoring](docs/algorithm_a_offline_scoring.md) |
| Case collection and retained CE batch runner | [Research workflow](docs/execute_module_workflow.md) |
| Case, log and workflow analysis | [Python tooling](docs/python_tooling_operator_guide.md) |
| Tool commands and report export | [Command reference](docs/python_tooling_quick_reference.md), [report export](docs/report_export_operator_guide.md) |

Active source lives in `src/`, guides in `docs/`, and regressions in `tests/`.
Dated `reports/` folders contain local outputs and a small whitelist of curated
release validation records. Legacy records remain in `archive/` and `history/`.
Private configurations, runtime logs and generated binaries stay local.

## Limitations

Real-environment ranking accuracy and performance remain under research and are not qualified. Historical finite-domain synthetic results do not establish external validity. A score, confidence label, recommendation, or value match does not establish semantic correctness or permission to act on a target.

The CT and C++ ID1 packages are experimental previews. Their controlled-target and regression checks do not qualify ranking effectiveness in an arbitrary application. Historical CE MVP and qualification experiments are separate from the standalone CT entry included here.

## Authorized use

This non-profit project is for learning and research in explicitly authorized, operator-owned environments. Unauthorized or unethical use is prohibited. Configuration and tests do not confer permission to access a third-party application or game.

Licensed under the [GNU General Public License v3.0](LICENSE).
