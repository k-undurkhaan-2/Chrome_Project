# Execute Module Workflow Runbook

This runbook documents the current execute-module workflow for the active project at:

```text
D:\armedforces.io-v2
```

All Cheat Engine runtime execution is manual. The PowerShell tools prepare local config, inspect logs, classify batches, and report safety status; they do not start CE.

## Future Detect-Only Provenance Gate (Design Only)

This section describes a proposed check-only gate. Its contract, checker and
tests are not included in the tracked repository, so a clean checkout does not
provide a supported command for this gate. The evidence-binding writer is also
future work; the existing preparation tools do not produce the proposed binding.

The proposed sole success status is `RECORD_CONSISTENCY_PASS_ONLY`, with
`authority_independently_verified=false` and `authorized_to_run=false`. The gate
would create no binding, consume no attempt, and grant no CE, registry or
baseline permission.

The intended sequence, once the contract, checker and binding writer are
delivered, is:

1. Obtain separate preparation authorization naming the exact target, case,
   session, intake, attempt, profile and output area.
2. Use the existing guarded preparation only under that authorization. Keep
   `quick` or `full`, `basic`, `execution_mode=disabled`, and `write_enabled=false`;
   no populated write/confirmation/arm fields are acceptable to this gate.
3. Independently observe the prepared target/address/value and process incarnation.
   A separately authorized evidence-binding writer must record the exact file
   digests, fresh observation, IDs, context and distinct references to preparation
   and prospective runtime decisions. The delivered contract must define the
   validity windows for preparation and observation.
4. Check the exact config, session, intake journal and binding files, together
   with the exact attempt and intake IDs. The delivered contract must specify
   the checker invocation and freshness rules. A record-consistency pass would
   still leave human verification of the actual owner decisions outstanding.
5. Only after independently verifying separate runtime authorization and current
   target/context may the operator perform the exact approved manual CE/Lua run.
   Any intervening change requires stopping and obtaining fresh evidence.
6. Review that exact returned batch. Classification requires its own applicable
   authorization; `post-full` is write-capable and is not an offline read-only check.
7. Decide registry admission and baseline acceptance independently. Historical
   batch `20261114-231541` remains `TECHNICAL_PASS / PROVENANCE_INCOMPLETE / REGISTRATION_HOLD`.

Future Chinese operator notice template (**design only; not executable until
the required components are delivered and separate authorization is verified**):

> 测试通知：仅在本次独立运行授权已核实后执行。模式为【quick 或 full，明确选定一个】；
> diagnostic_level=basic；detect-only；execution_mode=disabled；write_enabled=false；
> 确认、写入请求及 arm 字段均为空。目标名称/用途【填写】，PID【填写】，进程启动时间【填写】，
> 机器/场景【填写】，真实地址【0x…】，观察值【例如 100.0】，类型 Float32，位模式【例如 0x42C80000】。
> 明确 case/session/intake/attempt/binding ID、独立观察人和时间、授权引用及允许输出目录。
> 步骤：①核对准备授权并完成受保护准备；②独立观察并由另行授权的记录工具保存绑定；
> ③用精确路径和 ID 运行只读 preflight；④人工核验独立运行授权及当前进程/场景；
> ⑤仅执行该授权指定的一次手动 CE/Lua 测试；⑥返回该精确 batch 的完整原始日志及 ZIP，
> 保留原文件名并提供 ZIP SHA-256；随后等待独立的分类、registry 和 baseline 决策。
> 停止条件：任一检查失败或缺失、记录过期、PID/启动时间/场景变化、地址或值变化、
> 配置/摘要变化、出现写入/arm 字段、日志不完整或授权范围不一致。停止后不得自动重跑、
> post-full、safe-reset、写 registry 或保存 baseline。

## Overview

The execute module workflow supports:

- detect-only quick and full validation
- guarded float writes
- expiring write arms
- restore config generation from successful write batches
- transaction tracking for write/restore pairing
- manual resolution of already-restored historical writes
- preflight safety checks through `doctor`

The fixed CE runtime command is:

```lua
dofile([[D:\armedforces.io-v2\src\execute_module-v5.2.0_batch.lua]])
```

## Safety First

Default operation should be detect-only. Live memory writes require explicit write mode, `write_enabled=true`, confirmation, a fresh write arm, full validation, stable rank guards, rank `A/W/B = 1/1/1`, and old-value checks.

Run these before and after risky work:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" doctor
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" status
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" execution-status -IncludeResolved
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" safe-reset -TargetValueFloat 100.0
```

After any successful write, restore the original value before returning to normal detect-only testing.

## Requirements

- Windows PowerShell
- Cheat Engine with Lua support
- Git
- The active checkout at `D:\armedforces.io-v2`

## Project Layout

```text
src/        Active Lua runtime modules and PowerShell tools
docs/       Project documentation
reports/    Reviewable reports
log/        Local runtime logs and generated local state, ignored by Git
archive/    Archived historical files
```

Main source entry points:

- `src/execute_module-v5.2.0_batch.lua`
- `src/mvp0_value_executor.lua`
- `src/mvp0_candidate_report.lua`
- `src/mvp0_foundlist_collector.lua`
- `src/test_session_tool.ps1`
- `src/case_config_tool.ps1`
- `src/batch_log_classifier.ps1`

## Common Commands

Run full preflight:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" doctor
```

List workflow commands or inspect one command:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" help
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" help -Command prepare-restore
```

Show current local config, recent classifier output, registry summary, and Git status:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" status
```

Preview what the next manual CE run would do:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" plan
```

Show current diagnostic/logging level:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" diagnostic-status
```

Check write/restore transaction safety:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" execution-status -IncludeResolved
```

Return to safe detect-only target config:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" safe-reset -TargetValueFloat 100.0
```

Compare recent clean full batches to the baseline:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" compare-full
```

Summarize case coverage for the rolling full baseline window:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" case-summary
```

Summarize the tested known-true-address library:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" case-library
```

## Baseline Management

Baseline files are local Markdown snapshots under:

```text
D:\armedforces.io-v2\log\baselines
```

They are ignored local state and must not be committed.

List local baselines:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" baseline-list
```

Show the current default `compare-full` baseline:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" baseline-current
```

Save a new baseline from the latest baseline-eligible full batches:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" baseline-save -Name "full_clean_YYYYMMDD" -Latest 20
```

Compare against a named baseline file:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" baseline-compare -Baseline "baseline_compact_basic_20260613_latest20.md"
```

`baseline-save` rejects path traversal and writes only under `log\baselines`.

## Coverage / Case Summary

Use `case-summary` when `compare-full` reports a coverage warning, or before saving a new baseline:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" case-summary -Latest 20
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" coverage-plan -Latest 20 -TargetUnique 13
```

The command is read-only. It does not run CE, does not write registry or baseline files, and does not modify local config.

It reports:

- current baseline-eligible batch count
- current unique `known_true_addr` count
- repeated addresses and top repeated address
- baseline target coverage, when a baseline is available
- estimated new distinct addresses needed for the rolling latest-N window

## Known True Address Lifetime

`known_true_addr` is scoped to the active manual CE/process/session/scene. It can be reused for extra full clean confirmations only while the same manual test session is still valid.

After the user stops the test, the process/session changes, the scene is refreshed, or the target address may no longer match the current runtime state, the address becomes historical evidence only. Historical addresses are useful for coverage analysis and baseline evidence, but they are not guaranteed reusable runtime targets.

Use `retest-queue -ActiveSession` or `sample-plan -ActiveSession` only when the same manual session is still active. Without `-ActiveSession`, treat the planner output as a new-sample collection guide and collect fresh current-session addresses.

## Active Manual Test Session

Use the local session marker when you are deliberately keeping the same CE/process/session/scene alive while collecting additional confirmations:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" session-start -Label "baseline collection"
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" session-status
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" sample-plan -ActiveSession
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" session-end -Reason "collection complete"
```

By default, `session-start` creates a manual-only marker. It does not bind to a process, does not run CE, does not set an expiry, and does not auto-end. Expiry is intentionally disabled by default in the engineering build. Run `session-end` when CE/process/scene changes or testing ends.

Optional process tracking can be enabled when you want the tool to auto-end the marker if the tracked process exits or restarts:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" session-start -Label "tracked collection" -TrackProcess -ProcessId 12345
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" session-start -Label "tracked collection" -TrackProcess -ProcessName "target-process-name"
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" session-watch -IntervalSeconds 10
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" session-watch -Once
```

`session-watch` is optional foreground polling for process-tracked sessions. It does not run CE and only writes ignored local session state under `log\`.

`session-start` is only a local operator marker stored under ignored `log\`. It does not prove permanent address validity, and it does not make historical addresses safe after the process or scene changes.

Use `sample-plan -ActiveSession` or `retest-queue -ActiveSession` only while the same CE/process/session/scene is still unchanged. After ending the session, or after any process/scene refresh, run `session-end` and treat old addresses as historical evidence only.

## Case Collection Flow

Use `collection-flow` before collecting a new current-session `known_true_addr`. It is a read-only navigator that checks the current project path, config safety, target consistency, active session marker, plan state, and coverage hints, then recommends the next operator step:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" collection-flow
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" collect-guide
```

`collect-guide` is an alias for the same output. These commands do not run CE, do not write `run_case_config.local.lua`, do not append registry records, do not save baselines, and do not auto-end active session markers. If a process-tracked session is stale, the guide reports `STALE_TRACKED_SESSION` and leaves the local session file unchanged.

Typical conclusions:

- `NO_ACTIVE_SESSION`: start a new manual session, manually verify a current-session address, then prepare a full detect-only case with `collect-prepare`.
- `READY_TO_COLLECT_CASE`: run `sample-plan -ActiveSession`, choose a currently valid address, prepare it with `collect-prepare`, run CE manually, then `post-current-case`.
- `STALE_TRACKED_SESSION`: manually review or end the stale session before collecting new addresses.
- `BLOCKED_WRITE_CAPABLE`: run `safe-reset -TargetValueFloat 100.0` before detect-only collection.
- `BLOCKED_INVALID_CONFIG`: reset or fix target pattern/float consistency before CE.

The CE command remains:

```lua
dofile([[D:\armedforces.io-v2\src\execute_module-v5.2.0_batch.lua]])
```

For normal sampling, prefer the one-shot collection wrapper over raw `prepare`:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" collect-prepare -KnownTrueAddr "0x25A061C7D48" -Profile full
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" prepare-collection-case -KnownTrueAddr "0x25A061C7D48" -Profile quick
```

`collect-prepare` runs the key preflight gates first: `doctor` must be `SAFE`, `plan` must be `detect_only / SAFE`, the target must be `100.0 / 0x42C80000`, execution must be disabled, an active manual test session must exist, and `KnownTrueAddr` must be a valid current-session hex address. Only after all gates pass does it call `prepare-current-case`.

`prepare-current-case` remains the lower-level guarded wrapper. It writes local config only after its own checks pass, appends a local prepared intake event, does not run CE, and shows the correct after-CE command.

## Case Intake Journal

The case intake journal tracks local current-case sampling state:

```text
D:\armedforces.io-v2\log\case_intake.local.jsonl
```

It is append-only, stored under ignored `log\`, and must not be committed. The journal records successful `collect-prepare` / `prepare-current-case` prepared events and matching `post-current-case` completion events.

Normal flow:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" session-start -Label "case collection"
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" collect-prepare -KnownTrueAddr "0x25A061C7D48" -Profile full
```

Run CE manually:

```lua
dofile([[D:\armedforces.io-v2\src\execute_module-v5.2.0_batch.lua]])
```

Then post the prepared case:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" post-current-case
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" case-intake-status
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" case-summary
```

`post-current-case` does not run CE. It appends a completed event only when the latest batch safely matches the latest open prepared intake by `known_true_addr`, validation profile, and batch log time after the prepare event. If there is no safe match, it refuses to mark the intake completed.

If a case was prepared but CE was not run, abandon the latest open prepared intake instead of leaving it open:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" case-intake-abandon -Reason "decided not to run CE"
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" abandon-current-case -Reason "validation no CE run"
```

Abandoning appends an `abandoned` event to the ignored local JSONL file. It does not rewrite old rows, does not run CE, and does not modify config. Open intakes are prepared events with no matching completed or abandoned event.

## Case Library / Test Matrix

Use `case-library` to review historical `known_true_addr` coverage, active-session observations when the session is still valid, and the historical sample matrix from `log\auto_output`:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" case-library
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" case-library -Latest 200
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" case-library -Profile full
```

The command is read-only. It does not run CE, does not write files, and does not modify local config. `known_true_addr` values in this report are reusable only within the same active manual test session; after the session ends, treat them as historical evidence only.

It reports per-address first/last seen batch, profiles seen, success counts, baseline-eligible counts, execution batch counts, invalid config counts, and `stable_case_candidate`.

## Stable Cases / Baseline Candidates

Use `stable-cases` to review stable evidence for baseline candidate coverage from collected logs:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" stable-cases
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" stable-cases -Latest 200
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" stable-cases -MinFullSuccess 1 -TargetUnique 13
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" stable-cases -ShowRejected
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" stable-cases -KnownTrueAddr "0x25A061C7D48"
```

`baseline-candidates` is an alias for the same read-only view. These commands do not run CE, do not write files, do not modify local config, and do not save a baseline. Use `baseline-save` separately when you intentionally want to write a local baseline snapshot under ignored `log\baselines`.

Stable here means stable evidence in collected logs, not permanent address validity. Old addresses are not guaranteed reusable after the manual session ends.

Use `-ShowRejected` to plan retests for addresses that are not yet stable baseline candidates. The output includes compact rejection reason codes and recommended retest actions. Use `-KnownTrueAddr` to inspect one address in detail; placeholder values such as `0x...` are rejected before any log scan.

## Retest Queue / Sample Plan

Use `retest-queue` to choose the next known true addresses worth collecting as clean full detect-only runs:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" retest-queue
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" retest-queue -Latest 200 -Limit 10
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" sample-plan
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" retest-queue -ActiveSession
```

`sample-plan` is an alias for the same read-only planner. These commands use rejected `stable-cases` data to rank addresses as `HIGH`, `MEDIUM`, `LOW`, or `BLOCKED`. They do not run CE, do not write files, do not modify local config, and do not save a baseline. Use `baseline-save` separately when you intentionally want to write a local baseline snapshot.

If the current manual test session is still active, listed addresses may be reused for additional full clean confirmations. Pass `-ActiveSession` only in that case. If the manual session has ended, use the queue as a new-sample collection plan and collect new current-session addresses instead.

## Detect-Only Workflow

1. Reset to a safe detect-only target:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" safe-reset -TargetValueFloat 100.0
```

2. Start an active manual session for current-session address collection:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" session-start -Label "detect-only collection"
```

3. Prepare a quick case with the one-shot collection wrapper:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" collect-prepare -KnownTrueAddr "0x25A061C7D48" -Profile quick
```

4. Preview the next run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" plan
```

5. Run CE manually:

```lua
dofile([[D:\armedforces.io-v2\src\execute_module-v5.2.0_batch.lua]])
```

6. Post the quick result:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" post-current-case
```

7. Prepare a full case with the one-shot collection wrapper:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" collect-prepare -KnownTrueAddr "0x25A061C7D48" -Profile full
```

8. Run `plan`, then run CE manually again with the same fixed `dofile(...)` command.

9. Post the full result:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" post-current-case
```

10. Compare clean full detect-only batches:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" compare-full
```

`compare-full` uses baseline-eligible full batches only, so execution batches and invalid config batches are skipped.

End the manual session when CE/process/scene changes or sampling ends:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" session-end -Reason "detect-only collection complete"
```

## Guarded Execution Validation and Manual Test Boundaries

This section describes the current guarded executor. Documentation and mocked
tests grant no CE execution, process access, runtime-config change, registry
admission or baseline update. The historical commands and example values in
the following workflow sections are not a current test plan.

The Full screening path is `main()` -> Full A/W/B and stable screening ->
`build_execution_rank_guard()` -> `evaluate_value_execution()` ->
`MVP0ValueExecutor.evaluate()`. A separately prepared Full execution run can
preview or write; Single screening never loads or calls the executor. Single
requires `execution_mode="disabled"` and `write_enabled=false`, even when old
write fields remain. A Single-result-to-write handoff is **not implemented**.
Never relabel its result as Full or supply invented A/W/B ranks.

The executor supports dry-run, one Float32 write, readback, captured original
values and a separate restore-only path. It fails closed for invalid
addresses/values, missing expected patterns, inconsistent case/session/profile
or Full rank evidence, failed reads, invalid
UTC arm windows, non-true write API returns and missing/mismatched readback.
Float32 proposals are rounded before writing; a supplied pattern must agree.
The arm is checked again after prewrite reads, and is expired at its deadline.

Use the following independent stages only after separate manual authorization:

1. **Preview:** prepare a fresh Full `dry_run` with `write_enabled=false`, the
   current verified address/old pattern and requested Float32 value. Keep all
   three `require_*` guards true. Inspect `execution_addr`, `old_value_*`,
   `requested_write_value_*`, `execution_identity_ok`, `rank_guard_ok`, and
   `execution_failure_class`. A valid unarmed preview has
   `execution_preconditions_ok=true`, `write_ready=false`,
   `write_readiness_failure_class=write_disabled`, `write_attempted=false` and
   `execution_success=false`. Dry-run does not require a write arm and always
   makes **zero** target writes. A preview pass is not authorization to write.
2. **Write:** separately confirm the current process, case/session, address,
   values and one-write limit, then prepare the existing guarded Full write
   configuration with a fresh request/arm and the exact confirmation text.
   Revalidate the real Full gates. One evaluator call makes at most **one**
   `writeFloat` call. `write_api_ok=true` records an explicit API success;
   `write_ok=true` and `execution_success=true` additionally require successful
   integer-pattern and Float32 readback. `run_valid` still describes screening;
   `execution_preconditions_ok` alone is not transaction success.
3. **Restore preview, then separate restore:** use the successful write batch's
   captured `rollback_value_float/pattern` and verified `readback_float/pattern`
   through restore preparation. The restore-only path skips collection and
   ranking. It rereads the source batch's summary and execution log, requires
   matching evidence of a successful write, and checks the recorded address and
   values against the restore config. It also validates a fresh operator
   attestation linking the source write, restore request, case and session,
   with matching source/current PID, process start time, executable and scene.
   These are checks of operator-supplied records; the executor does not
   independently measure process identity (`restore_process_measured=false`).
   Both preview and restore require source evidence, the attestation and an
   unused restore request ID distinct from the source write request. Require
   the current value to match the written state and preview with zero writes.
   Before writing, obtain separate authorization and a fresh restore arm of
   at most 10 minutes for at most **one** restore write. The executor reserves
   the request before writing; it remains consumed if a later check or write
   fails. Check `restore_source_evidence_ok`,
   `restore_identity_basis=operator_reconfirmed`, `restore_request_reserved`,
   `restore_attempted`, `restore_write_ok` (API result), `restore_readback_ok`,
   and `execution_success`. Successful restoration means the captured original
   pattern and Float32 have both been read back.

`rollback_available=true` only records an original value for a possible later
restore. It is never evidence that restoration happened. No failure performs
an automatic rollback or retry. An API failure can leave memory uncertain;
stop and inspect it before requesting a new operation. The restore-only path
uses the original write evidence and current-value checks without rerunning
collection or constructing new A/W/B ranks. UTC arm freshness and
matching labels do not prove that a process incarnation is unchanged.

Chinese manual-test notice template (**requires separate authorization**):

> 本次人工测试须另行批准。先仅申请 Full dry-run/preview，写入上限 0 次。
> 测试时人工确认：进程名称/用途【填写】、PID【填写】、启动时间/当前场景【填写】、
> session【填写】、case【填写】、目标地址【0x…】、当前原始 Float32【填写】及 pattern【0x…】、
> 请求 Float32【填写】及 pattern【0x…】；不得沿用历史 PID、地址或假定原值仍为 100.0。
> 后续受控写入须独立授权，最多 1 次 writeFloat；恢复须再独立确认，最多 1 次 writeFloat；
> 完整成功写入/恢复周期上限合计 2 次，dry-run 和恢复 preview 均为 0 次，不自动重试。
> 恢复前核对来源 summary 与执行日志一致，并提供新鲜的人工进程身份确认记录；
> 恢复请求 ID 必须与来源写入请求不同且未使用；一旦标记为已使用，即使后续失败也不得复用。
> 写后同时核对整数位模式和 Float32；恢复前核对当前值仍是已写入值，恢复后核对保存的原值。
> 留存本次各 batch 的完整 summary、对应执行日志和 diagnostic diff，记录请求 ID、arm 时间、
> 所有执行/恢复状态字段和人工核对结果。沿用获批日志目录，后续报告放入 reports/YYYY-MM-DD/。
> 任一身份、地址、值/pattern、Full guard、授权或有效期不符，读写 API 失败、读回缺失/不符、
> 进程重启/场景改变或日志不完整，立即停止；不得强制恢复、自动重跑或更新 Registry/Baseline。

## Guarded Write Workflow

1. Run preflight:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" doctor
```

2. Prepare a guarded write:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" prepare-guarded-write -KnownTrueAddr "0x25A061C7D48" -WriteValueFloat 999.0 -ConfirmWrite
```

3. Preview the armed write and confirm `danger_level = WRITE_CAPABLE` only when you are ready:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" plan
```

4. Run CE manually before the write arm expires:

```lua
dofile([[D:\armedforces.io-v2\src\execute_module-v5.2.0_batch.lua]])
```

5. Inspect execution output:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" post-execution
```

Expected successful write signals:

- `transaction_type = write_success`
- `write_attempted = true`
- `write_ok = true`
- `readback_ok = true`
- `rollback_available = true`

The default write arm expires after 10 minutes. If it expires, regenerate the write config before running CE.

## Restore Workflow

1. Prepare restore config from a successful `write_success` batch:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" prepare-restore -BatchId "YYYYMMDD-HHMMSS" -EnableWrite -ConfirmWrite
```

Replace `YYYYMMDD-HHMMSS` with a real batch id, for example `20260613-225514`.

2. Preview the restore and confirm `next_run_type = restore_write` before running CE:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" plan
```

3. Run CE manually:

```lua
dofile([[D:\armedforces.io-v2\src\execute_module-v5.2.0_batch.lua]])
```

4. Inspect restore output:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" post-execution
```

Expected successful restore signals:

- `transaction_type = restore_success`
- `write_attempted = true`
- `write_ok = true`
- `readback_ok = true`

5. Reset to safe detect-only config:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" safe-reset -TargetValueFloat 100.0
```

6. Run a full detect-only batch afterward to verify the restored target state.

## Transaction Safety

Check current transaction status:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" execution-status -IncludeResolved
```

If a historical `write_success` was restored manually outside the logged restore workflow, mark it resolved:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" mark-write-resolved -BatchId "YYYYMMDD-HHMMSS" -Reason "manual restore to 100.0"
```

Use manual resolution only after confirming the live value was restored.

## Diagnostic Levels

Default daily runs should use compact/basic diagnostics:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" set-diagnostic -Level basic
```

Check the current diagnostic and logging state:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" diagnostic-status
```

Available levels:

- `basic`: default daily mode, compact output.
- `debug`: targeted investigation only; reset to `basic` afterward.
- `trace`: deep investigation only; logs can be large, reset to `basic` afterward.

Enable investigation diagnostics explicitly:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" set-diagnostic -Level debug
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" set-diagnostic -Level trace
```

Diagnostic logs are local runtime output under `log/` and must not be committed.

## Doctor / Preflight

Run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\armedforces.io-v2\src\test_session_tool.ps1" doctor
```

The doctor checks:

- project path
- required source files
- local config presence and ignore status
- config validation
- execution write/confirm/arm safety
- diagnostic level policy
- target float/pattern consistency
- active unpaired writes
- baseline comparison status
- ignored local log/config files
- staged local safety files

Exit code behavior:

- `SAFE`: exit `0`
- `ATTENTION`: exit `0`, review warnings
- `FAIL`: exit `1`

## Git Hygiene

Do not commit:

- `log/`
- `log/*.jsonl`
- `log/baselines/*.md`
- `src/run_case_config.local.lua`
- `src/run_case_config.local.lua.bak`
- `docs/codex_tasks/`

Before committing:

```powershell
git status --short
cmd /c git diff --check -- docs/execute_module_workflow.md README.md
```

The intended commit for this runbook should include only `docs/execute_module_workflow.md`.

## Troubleshooting

`<WRITE_BATCH_ID>` is a placeholder. Replace it with a real batch id such as `20260613-225514`.

`missing_execution_arm` means the write config is missing arm fields. Regenerate the guarded write or restore config.

`execution_arm_expired` means the write arm expired. Regenerate the config and run CE before the next expiry.

`restore_old_value_mismatch` means the current value does not match the expected current value from the write batch. Do not force restore; inspect the current memory state first.

`missing_execution_addr` means the executor could not determine a safe write address. Re-run full detect-only validation and inspect execution fields.

`invalid_config_mismatch` means `target_value_pattern` does not match `target_value_float`. Run config validation and reset the target if needed.

`known_true_value_mismatch` means the known true address was found but does not contain the expected target value. Check whether a write changed the target value.

`NOT_BASELINE_ELIGIBLE` means the batch should not be used as a clean detect-only baseline. Use `compare-full`, which filters to baseline-eligible full batches.
