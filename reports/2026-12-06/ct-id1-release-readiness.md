# CT and native ID1 pre-release readiness

Release series: `v2.0.0-alpha.1`.

## Scope

The runtime assets contain only standalone CT ID1 and native C++ ID1.
The CT targets Cheat Engine 7.6 x64 / Lua 5.3 on Windows. Its template and four
embedded Lua modules are now tracked together with the public configuration,
builder, guide, and regression fixtures. The C++ package uses CER ABI V3 in
the external isolated host; it does not require a Lua interpreter.

The batch runner, offline scoring tools, initial-pool collector, earlier Alpha
orchestration, qualification infrastructure, and test drivers are not runtime
package contents. Existing research source remains in the repository.

## Source and packaging

- CT generation embeds the current tracked scorer, including the deferred text
  construction optimization, rather than reusing an older generated table.
- The frozen predictor retains its model definition, coefficients, temperature,
  and leader tolerance. Oracle inputs are tracked and hash-checked, so the
  regression suite can run without historical Git objects.
- The CT builder packages the public configuration only. Both release builders
  require an empty output directory and record version and source commit.
- Private configuration, generated CT/ZIP files, auto-saves, runtime status,
  and native test output are excluded from the source change.
- Each final runtime asset carries a build receipt. Release asset checksums and
  the signed source tag identify the published artifacts.

## Validation before source freeze

- 522 CT, frozen-model, offline full-population and collector-interface tests
  passed. These include embedded-source identity, relocation, configuration
  reload, complete-pool ranking, ambiguity, cancellation, failed writes,
  cleanup, release packaging, and public-configuration provenance.
- 38 C++ tests passed: 14 Lua/C++ score-parity cases, 10 ABI fault cases,
  and 14 real isolated-host integration cases with CER v0.6.2.
- MSVC x64 C++17 release compilation succeeded with warnings treated as errors.
- Real Cheat Engine 7.6 smoke passed against its own disposable target. All
  2,101 initial candidates were inspected and scored. The unique model winner
  had baseline rank 2. Public-example value 125 and interval 1,000 ms were used;
  first write/readback, decrease/rewrite, unreadable-value stop, ID1 clearing,
  and absence of further writes passed.
- The smoke driver uses the public example with its own PID and memory bounds;
  it does not read a private configuration or operate on an existing target.
- The native release builder rejected a nonempty output directory before
  compilation. PowerShell parsing and Git whitespace checks passed.

## Compatibility and limits

Lua 5.4 API-double coverage is not a claim that the CT runs in CER Lua 5.4.
The supported CT host for this preview remains CE 7.6 / Lua 5.3. Earlier native
ID1 evidence also records CER v0.6.1 compatibility; this release preparation
used v0.6.2. The two public examples retain their respective settings: CT writes
125 at 1,000 ms intervals; C++ writes 1,250 at 100 ms intervals. Both start with
PID zero and require an explicit target selection.

Stop ends maintenance without restoring an earlier value. Controlled-target
and regression results do not qualify ranking accuracy or performance in an
arbitrary application. This remains an experimental pre-release.
