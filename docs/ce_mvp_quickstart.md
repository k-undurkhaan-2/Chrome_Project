# Standalone CE table: ID1 scan and value maintenance

The prepared table runs in Cheat Engine 7.6 x64 / Lua 5.3 on Windows. It embeds
`ce_mvp.lua`, `mvp0_candidate_report.lua`, `mvp0_foundlist_collector.lua` and
`mvp0_frozen_choice.lua`. The original Single modules provide unchanged feature
extraction and baseline scoring. The frozen choice model determines the final
selection. No external runtime modules, model files or Python process are required.

## Run the delivered table

1. Extract the CT ID1 release ZIP. Keep `ce_mvp.local.CT` and
   `ce_mvp_config.local.lua` in one folder. Set `target_pid` to the current target
   PID and review `write_value` and `monitor_interval_ms` before the first Start.
   The packaged config is the public example with PID zero. For a source-only
   table build, copy `src/ce_mvp_config.example.lua` beside the generated CT as
   `ce_mvp_config.local.lua`; preserve any existing configuration.
2. Open the CT in CE. Loading the table does not attach, scan or write.
3. Check **ID1**. It rereads the config, attaches its numeric PID, performs the
   exact scan, passes the entire initial pool through baseline scoring and the
   frozen model, and writes the configured value to the unique model leader if
   its original hard filter passes. An ambiguous leader set stops without writing.
4. **ID3** shows that address and its current Float value. The runner disables
   the row's freeze checkbox so it cannot continue writing independently.
5. **ID2** prints cached progress/status. Toggle it again to refresh the output.
6. Uncheck **ID1** to stop. A new deliberate Start rereads the config and rescans.

To use a different PID, stop, edit `target_pid` and check ID1 again. Neither code
changes nor table regeneration are needed. The PID must exist and be accessible
to CE; the complete baseline and frozen model evaluate its memory candidates.
There is no process-name or PID allowlist and no fixed test-input requirement.

The CT uses the config beside the currently opened table. Its prepared absolute
config path points beside the generated output CT and is a fallback for hosts
that do not expose the opened filename or SaveDialog property.
When the table filename is known, a missing sibling config is an error; the
runner does not silently use a config from another installation.

This release targets **Cheat Engine 7.6 x64 / Lua 5.3 on Windows**.
CER Lua 5.3/5.4 execution of this table has not been validated. The Lua 5.4
API-double tests cover internal behavior only. No Python installation is needed
to run the packaged CT. The C++ ID1 package uses a separate native CER entry.

An already loaded legacy **H3-A7 Start** table can still call the saved
`ce_mvp.lua` with `start()` and no arguments. That compatibility entry now loads
the native baseline/model files beside the saved Lua file, reads the current
table's sibling config, and replaces an inactive cached Alpha API. Legacy Stop
and Status use the same native runtime. Active or failed-cleanup runtimes must
be stopped or resolved first. This compatibility call requires the source files;
the rebuilt standalone CT remains the preferred entry and embeds those files.

## Configuration

`ce_mvp_config.example.lua` is the public template for a new installation.
The release builder uses that template only and never packages a private local
configuration. Preserve an existing config when upgrading.

| Setting | Behavior |
| --- | --- |
| `target_pid` | Positive numeric PID passed directly to CE `openProcess`, then checked against CE's opened PID. |
| `screening_profile`, `value_type` | If present, must be `single` and `float32`. |
| `write_enabled` | Must be `true` for this writing product. |
| `write_value` | Finite Float32 target, written and immediately verified by Float32 bit equality. |
| `scan.target_value_float` | Finite Float32 exact search value. CE scans its exact 4-byte representation using a hexadecimal Dword scan. |
| `scan.target_value_pattern` | Optional; if supplied, must equal the search value's Float32 bits. |
| `scan.start_address`, `scan.stop_address` | Optional paired numeric/hex bounds; absent means user address space `0x10000..0x7FFFFFFFFFFF`. |
| `monitor_interval_ms` | Positive interval between checks, subject to CE timer scheduling. Read again on each Start; not fixed to the example. |
| `scan_timeout_ms` | Optional timeout for scanning plus full collection/ranking; default 120000 ms. No partial result is written on timeout. |
| `scan.collection_batch_size`, `scan.collection_slice_ms` | Optional cooperative processing checkpoints; defaults 256 operations / 10 ms. These do not cap the population. |

Other fields in the current config are unused by this independent runner.
In particular, `scan_budget=2000` and `max_candidates=20` cannot truncate the
initial address pool. There are no rescan/backoff, diagnosis, qualification or
mode-selection branches in the product runtime.

CE scans four-byte-aligned writable memory, including private, image and mapped
memory. Every initialized FoundList address is supplied to the original
collector. The collector's existing deduplication and target-match filtering
remain in force. All surviving candidates receive the original cohort scoring
and then frozen prediction; count budgets and the model's training competitor
window do not prune this population. Prediction yields between rows and retains
the same scan timeout, Stop and target-identity checks. Full consumption and
complete baseline/model scoring are checked before any write.

The embedded `conditional_choice_linear_ridge_0.1` predictor uses its frozen
coefficients, seven observed words and 13 baseline score components. It does not
fit a model, consult truth labels or reread features from a changed target pool.
Every candidate receives its model score; the unique highest model score and
that row's original `hard_pass` determine the first write. Two or more leaders
within the frozen `1e-10` tolerance produce `AMBIGUOUS_MODEL_RANKING` and no write.
Empty pools, failed hard filters and model failures also produce no write or
fallback to the old ordering.

`ACCEPT`, `REVIEW` and `REJECT` remain available as `baseline_recommendation`.
They describe the original baseline result, not the model's chosen row or score
scale, and are not an additional execution gate. The model's selected row has
its own `score`, `baseline_score` and `baseline_rank` in ID2.

## Monitoring and stopping

After the first verified write, the runner checks the same selected address at
the configured interval. A finite value below `write_value` triggers a rewrite.
Equal or higher values are left alone. The current value is checked again just
before a rewrite, so a recovered value is not overwritten. Every write has
immediate readback verification.

The first failed/nonfinite read stops the timer and clears ID1. CE 7.6 displays
an unreadable Float as `??`; this is the question-mark state described as `???`
in the request. The runner does not wait for `invalid_confirmations`, retry,
automatically reattach or rescan. Target switches, write failures and readback
mismatches also stop. Stop never restores the old value. If resource cleanup
fails, the table requires a fresh CE session before another Start.

ID2 prints `config_path`, model name, PID, search value/bits, scan bounds,
collection settings, timeout, monitor interval and write target. These are the
validated parameters captured at Start. It also reports raw/inspected/filtered/
scored/model-scored counts, prediction status, leader count, selected address,
model and baseline scores, last observed value, write/rewrite counts and stop
reason. Status printing does not trigger another memory read or scan.

`algorithm_compute_ms` measures elapsed time from ranking start through complete
baseline scoring, frozen prediction and sorting. `scan_and_rank_ms` measures
from native scan setup to the same completion. Both include cooperative timer
waits; neither is isolated CPU time. Incomplete prediction does not publish
completion timing; a completed ambiguous result may have timing but cannot write.

## Rebuild and verify

Only developers changing source need Python:

```powershell
& .venv/Scripts/python.exe src/prepare_ce_mvp.py
& .venv/Scripts/python.exe -m pytest tests/test_ce_mvp_native.py tests/test_frozen_choice_lua.py -q
```

Install `pytest` and `lupa` in that environment first. The tests use Lupa's Lua
5.3 and 5.4 backends and tracked frozen-model oracle inputs; full Git history is
not required. Generated CT output defaults to
`reports/YYYY-MM-DD/ct-id1-build/ce_mvp.local.CT`. `--output <path>` selects another
table destination. The builder embeds the current four source modules, so
regenerate after changing any of them; do not hand-edit the generated CT.

To make a versioned package from a clean release commit:

```powershell
$sourceCommit = git rev-parse HEAD
& .venv/Scripts/python.exe src/prepare_ce_mvp.py --package-dir reports/2026-12-06/ct-id1-release --release-version 2.0.0-alpha.1 --source-commit $sourceCommit
```

Choose a new empty output directory for each build. The ZIP contains the CT,
public configuration and its example, this guide, the license, and `build.json`
with the version, source commit, required host/Lua version, and source/table
hashes. The runtime package does not include the offline API, batch runner,
initial-pool collector, test drivers, or the Python builder.

For a manual real-CE smoke on Windows with CE installed at its default location:

```powershell
& .venv/Scripts/python.exe tests/ce_mvp_native_smoke.py 2101
```

The driver launches its own disposable target and CE session, binds its PID and
allocated memory bounds in a copy of the public example, and exercises the generated
table's actual ID1 script. It never reads the private local configuration.
With at least two candidates, the model must select a different winner than the
baseline. It checks native attach, full-pool prediction, configured write value
and interval, write, decrease/rewrite,
unreadable display, automatic ID1 disable and continued absence of writes.
Neither this test driver nor its controlled input is shipped or referenced by
the product. The product's only runtime files are the CT and local config.
