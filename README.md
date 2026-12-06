# armedforces.io-v2

ID1 selects a Float32 address using full-pool baseline scoring, frozen choice
prediction and typed-context refinement, then writes and monitors the selected
value. Two runtime packages implement the same frozen
`frozen_choice_context_v1` ranking model.

**v2.1.0 is being prepared for release.** See the
[release notes](docs/releases/v2.1.0.md) for changes, upgrade guidance and
acceptance status. Published downloads are on the
[Releases page](https://github.com/k-undurkhaan-2/Chrome_Project/releases).

## Choose a runtime

| Runtime | Requirements | Entry point | Guide |
| --- | --- | --- | --- |
| Native Cheat Engine table | Windows x64, CE 7.6 / Lua 5.3 | `ce_mvp.local.CT` | [Lua ID1](docs/ce_mvp_quickstart.md) |
| C++ DLL for CER | Windows x64, CER v0.6.1/v0.6.2 with `cer-script-host.exe`, isolated mode | `Invoke-CerId1.ps1` | [C++ ID1](docs/cer_id1.md) |

Install CE or CER separately. The CT embeds its five Lua modules and frozen
models; no Python, external Lua files or CER are needed to run it. The prebuilt
C++ DLL needs no compiler or Lua interpreter. CER runs it in an external
companion process.

## Quick start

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

## Contributing and authorized use

Follow [AGENTS.md](AGENTS.md): keep source and outputs in their designated
directories, use focused conventional commits, and validate affected behavior.

This non-profit project is for learning and research in explicitly authorized,
operator-owned environments. Controlled tests and a score do not establish
accuracy in an arbitrary application.

Licensed under the [GNU General Public License v3.0](LICENSE).
