# Native CE 7.6 / Lua 5.3: ID1 v2.1.0

**Release preparation: not published yet.** The C++ path has operator-reported
manual acceptance. Intended-application manual acceptance of this Lua path is
pending; parity and disposable-target smoke results are separate evidence.

The prepared table runs in Cheat Engine 7.6 x64 / Lua 5.3 on Windows. It embeds
`ce_mvp.lua`, `mvp0_candidate_report.lua`, `mvp0_foundlist_collector.lua`,
`mvp0_frozen_choice.lua` and `mvp0_context_choice.lua`. It ports the C++ v2.1.0
`frozen_choice_context_v1` selection algorithm into native CE Lua. The original
Single modules provide unchanged feature extraction and full-cohort baseline
scoring, followed by frozen choice prediction and typed-context refinement.
No external runtime modules, model files, CER, DLL build or Python process are
required to run the prepared CT.

## Run the delivered table

1. Keep `ce_mvp.local.CT` and the existing `ce_mvp_config.local.lua` in one folder.
2. Open the CT in CE. Loading the table does not attach, scan or write.
3. Check **ID1**. It rereads the config, attaches its numeric PID, performs the
   exact scan, passes the entire initial pool through baseline scoring and the
   first-stage model, refines the complete close-candidate band, and writes the
   configured value to the unique final leader if its original hard filter
   passes. An ambiguous leader set stops without writing.
4. **ID3** shows that address and its current Float value. The runner disables
   the row's freeze checkbox so it cannot continue writing independently.
5. **ID2** prints cached progress/status. Toggle it again to refresh the output.
6. Uncheck **ID1** to stop. A new deliberate Start rereads the config and rescans.

To use a different PID, stop, edit `target_pid` and check ID1 again. Neither code
changes nor table regeneration are needed. The PID must exist and be accessible
to CE; the complete baseline and frozen model evaluate its memory candidates.
There is no process-name or PID allowlist and no fixed test-input requirement.

The release CT uses only the config beside the currently opened table. It embeds
no build-machine config path. If the opened filename or SaveDialog property is
unavailable, Start reports `CT_PATH_UNAVAILABLE` before attaching; open the saved
CT in CE before starting. Local table-only builds retain an absolute fallback
beside their generated output CT for hosts that do not expose the opened filename.
The release table reads config through CE's UTF-8-capable file stream, so moved
folders can contain spaces or Unicode characters. This reader is local to the
embedded runtime's environment; it does not replace CE's global `loadfile`.
When the table filename is known, a missing sibling config is an error; the
runner does not silently use a config from another installation.

An already loaded legacy **H3-A7 Start** table can still call the saved
`ce_mvp.lua` with `start()` and no arguments. That compatibility entry now loads
the native baseline/model files beside the saved Lua file, reads the current
table's sibling config, and replaces an inactive cached Alpha API. Legacy Stop
and Status use the same native runtime. Active or failed-cleanup runtimes must
be stopped or resolved first. This compatibility call requires the source files;
the rebuilt standalone CT remains the preferred entry and embeds those files.

## Configuration

The existing local config is retained byte for byte. `ce_mvp_config.example.lua`
is a template for a new installation; do not overwrite an existing private
config with it. Its defaults match C++ v2.1.0: search 100, write 1250, monitor
every 100 ms, and a 120000 ms scan/ranking deadline. Set a current numeric PID
before Start. Upgrading the CT does not change values in an existing config.

The v2.0.0-alpha.1 Lua package used defaults of write 125 and monitor every
1000 ms. The v2.1.0 defaults are 1250 and 100 ms. Existing configurations retain
their values; stop the old session and extract into a separate folder before
carrying your configuration forward. The release ZIP includes both a PID-zero
`ce_mvp_config.local.lua` and the public example, plus this guide, `LICENSE`
and `build.json`. It does not include a Python runtime or test drivers.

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
| `scan_timeout_ms` | Optional timeout for scanning, full collection/ranking and context reads; default 120000 ms. No partial result is written on timeout. |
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
Every candidate receives its first-stage `model_score`.

The second stage uses the C++ `id1/context_model.hpp` frozen ridge-1 coefficients
and its exact offset order. Its source commit and model SHA-256 are recorded in
`mvp0_context_choice.lua` and `id1/algorithm.json`. Every candidate within
`2.0 + 1e-10` score points of the first-stage maximum enters the band. A band
with one member requires no context read. Otherwise, each band member receives
one complete `readBytes(address - 128, 260, true)` snapshot. The 65 words cover
offsets -128 through +128; the central searched word is excluded from the model
and must still equal the candidate's collected value. The 64 neighboring words
provide seven typed indicators each. Zero coefficients are omitted from the
embedded representation without changing the model.

Only the band is reordered by `context_score = model_score + adjustment`.
Candidates outside it cannot become the final leader through refinement.
There is no band-size cap, runtime fitting, or fallback after a short/failed
read, missing byte, changed value, timeout or cancellation. Checkpoints between
candidates preserve Stop responsiveness. Lua's `table.sort` cannot yield from
its comparator; deadline/identity checks run before and after refinement sorting.

Two or more final leaders within `1e-10` produce `AMBIGUOUS_MODEL_RANKING` and
no write. The final leader's original `hard_pass` still gates execution. Empty
pools, failed hard filters and model failures produce no write or fallback.

`ACCEPT`, `REVIEW` and `REJECT` remain available as `baseline_recommendation`.
They describe the original baseline result, not the model's chosen row or score
scale, and are not an additional execution gate. The model's selected row has
its own `baseline_score` and `baseline_rank` in ID2. `model_score` always means
the first-stage score; `context_score` is present only after refinement. `score`
is the final selection score, retaining the Lua status field for compatibility.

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

ID2 prints `version=2.1.0`, `ranking_model=frozen_choice_context_v1`, `config_path`,
model name, PID, search value/bits, scan bounds,
collection settings, timeout, monitor interval and write target. These are the
validated parameters captured at Start. It also reports raw/inspected/filtered/
scored/model-scored counts, prediction status, leader count, selected address,
model/context/baseline scores, `context_candidate_count`, last observed value,
write/rewrite counts and stop reason. `write_attempts` counts dispatched writes;
`write_count` and `rewrite_count` count only successful exact readbacks, matching
C++. Status printing does not trigger another memory read or scan.

`algorithm_compute_ms` measures elapsed time from ranking start through complete
baseline scoring, frozen prediction, context reads/refinement and sorting. `scan_and_rank_ms` measures
from native scan setup to the same completion. Both include cooperative timer
waits; neither is isolated CPU time. Incomplete prediction does not publish
completion timing; a completed ambiguous result may have timing but cannot write.

## Rebuild and verify

Only developers changing source need Python:

```powershell
& .venv/Scripts/python.exe src/prepare_ce_mvp.py
& .venv/Scripts/python.exe -B -m pytest tests/test_ce_mvp_native.py tests/test_id1_lua_context.py -q
```

The no-argument generator keeps its existing local output and does not modify
private configuration. For release packaging, use a clean source export and:

```powershell
python src/prepare_ce_mvp.py --package-dir <empty-output-directory> --release-version 2.1.0 --source-commit <full-source-commit>
```

Replace the angle-bracket placeholders with actual values. The builder rejects
nonempty output directories and mismatched product metadata. It creates
`armedforces-io-v2.1.0-ct-id1-ce76-lua53.zip` from public inputs only. `build.json`
records the source commit, frozen algorithm, all five module hashes and shipped
file hashes. The release CT is portable; the local table-only fallback is omitted.

For C++ parity, build the current reference driver, set its path and run the
same Lua pipeline plus the existing first-stage parity tests:

```powershell
./src/Build-CerId1.ps1 -ScoringOnly -OutputDirectory reports/2026-12-07/lua-v2.1.0-cpp-reference
$env:ID1_SCORE_DRIVER = (Resolve-Path reports/2026-12-07/lua-v2.1.0-cpp-reference/id1_score_driver.exe).Path
& .venv/Scripts/python.exe -B -m pytest tests/test_ce_mvp_native.py tests/test_id1_lua_context.py tests/test_id1_cpp.py -q
```

The driver-dependent tests skip when `ID1_SCORE_DRIVER` is unset. The frozen
coefficient checks, band boundaries, faults, full 2101-member context band and
CT lifecycle tests run without a compiler. Tests use both Lua 5.3 and 5.4; the
product target and native smoke are CE 7.6 x64 / Lua 5.3.

For a manual real-CE smoke on Windows with CE installed at its default location:

```powershell
& .venv/Scripts/python.exe tests/ce_mvp_native_smoke.py 2101
```

To check a delivered CT, extract its ZIP, then add
`--package-dir <extracted-package> --output-dir <new-smoke-directory>` to that
command. This copies the delivered CT unchanged into the smoke directory and
uses only its public config; it does not regenerate the CT. The driver modifies
an isolated configuration copy, instruments a separate trainer, and verifies
that the copied CT's SHA-256 is unchanged. Use a moved directory, including
spaces or Unicode characters, when checking release portability.

The driver launches its own disposable target and CE session, binds its PID and
allocated memory bounds in an isolated config copy, and exercises the generated
table's actual ID1 script. If there is no local config, it uses the example.
With at least two candidates, every first-stage score ties and only the final
candidate's +32 word distinguishes it. The entire band must receive context
refinement. It checks native attach, version/model identity, full-pool prediction,
configured write value and interval, write, decrease/rewrite,
unreadable display, automatic ID1 disable and continued absence of writes.
Neither this test driver nor its controlled input is shipped or referenced by
the product. The product's only runtime files are the CT and local config.

Static C++/Lua parity compares identical supplied observations. Separate live
scans can observe different changing memory. CE's attachment, scan completion
and timer APIs also differ from CER's process-creation identity and scan metadata;
Lua checks the currently opened PID and complete FoundList consumption. Neither
static parity nor a disposable-target smoke establishes application-specific
accuracy. A verified application run remains the final acceptance check.
