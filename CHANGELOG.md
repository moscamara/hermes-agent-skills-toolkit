# Changelog

## 0.2.0 (development preview, 2026-12-15)

- Default to generic metadata checks. Retain the short-description advisory only under the Hermes profile. Add focused Codex, Claude, OpenClaw and Cursor checks.
- Scan ZIP, ZIP-based .skill and installed user locations. Review script capabilities without running candidate code or calling a model.
- Reject named credential stores without opening them. Report gaps explicitly, including macOS metadata and excluded directories.
- Add grouped terminal and offline HTML reports, JSON summaries, safe output creation and baseline create/verify commands. Retain format 1 manifests and legacy JSON commands.
- Prioritize skill folders with errors. Flag selected instruction overrides, private-file references, display controls and Codex MCP tools.
- Preserve UTF-8 descriptions in artifact checks. Replace same-version builds in the selected virtual environment.
- Build a portable Python application from the verified scanner and pinned PyYAML. Include a Thai macOS launcher and an optional composite action for Linux runners.
- A stricter scan may now flag scripts, private filenames or nested archives that older versions accepted. Read the profile and migration guide before updating CI.

## 0.1.4 (2026-12-15, credential hardening preview)

- Reject common local credential stores in tracked source before copying files. Require the exact submitted file inventory in scanner reports.
- Construct fresh maintainer process environments without inheriting caller variables, proxy credentials, authentication agents, home configuration or PATH.
- Add a fixed-task standard-library launcher with isolated startup and site initialization disabled before reviewed third-party tools load. Use it for documented setup, build, install, audit, tests and CI tasks.
- Create private working, home, configuration, cache and temporary directories from trusted OS locations; ignore caller temp settings and disable or redirect Git/pip/netrc configuration.
- Discover system Git at fixed OS locations. Run venv/ensurepip bootstrap under the same clean environment and keep process output/lifetime bounded.
- Redact distribution-verifier argument, filesystem and child-process failures without hiding test or audit outcomes.
- Add synthetic credential/environment regressions and native Windows coverage without reading real keys.
- Resolve a fail-closed Windows compatibility issue with native process-profile lookup, bounded token handling and a permanent Boolean-only isolation probe.
- Extend publication review to accessible Actions logs, PR/comment text and reachable history. Record individual Git-object false-positive classification and external account-setting limitations.

## 0.1.3 (2026-12-14, development preview)

- Anchor supported POSIX traversal and reads to verified directory descriptors. Add portable identity checks, cross-device rejection, bounded depth and reliable resource cleanup; retain the static-tree requirement on every platform.
- Handle Windows path/descriptor timestamp semantics through compatible cross-API identity checks while retaining full metadata comparisons within each API; verify native behavior in CI.
- Reject baseline container expansion before JSON allocation. Restrict numeric parsing to the supported schema and reject serialized manifests exceeding the reader's byte limit.
- Keep JSON stdout stable across encodings/newlines. Redact invalid CLI argument errors and reject decoded YAML control/format characters.
- Enforce portable paths, reject case/Unicode-normalization collisions, and require the exact SKILL.md filename while inspecting differently cased metadata files.
- Require Python 3.11 or newer; expand CI to Python 3.11–3.15 on Linux and Python 3.15 on macOS/Windows.
- Add universal artifact hashes, binary-only downloads, offline isolated builds and hash-verified installation with a pinned installer.
- Validate complete distribution contents, metadata, source-byte equality and wheel RECORD; reject unexpected executable files and runtime dependencies before installation.
- Validate raw ZIP member names before parser normalization or NUL truncation, and retain exact-byte baseline boundary fixtures on Windows.
- Audit runtime and locked tooling dependencies. Add a bounded, isolated tracked-source secret gate with index/snapshot identity checks and no credential verification or inline allowlist suppression.
- Extend adversarial regressions and record actual platform results, residual race limitations and the distinction from an independent security audit.

## 0.1.2 (2026-12-14, development preview)

- Handle malformed explicitly tagged YAML without crashing or exposing input through tracebacks; continue inspecting other files.
- Detect recognizable tokens after filename prefixes such as underscores while retaining ordinary long task/risk filenames.
- Preserve unsafe-file classification when authoritative reads detect hard links on Windows.
- Validate a single skill directory against its actual containing folder name.
- Emit non-strict manifest warnings on stderr; keep strict manifest output empty on failure.
- Reject Unicode control, format, surrogate and line-separator characters in report paths while retaining ordinary Unicode filenames.
- Pin tested runtime/build dependencies and current GitHub Action commits; add weekly checks and a strict audit of resolved runtime dependencies.
- Build and validate the source distribution and wheel on every CI platform; test installed CLI behavior outside the checkout.
- Update release evidence and threat-model documentation. See [TEST_REPORT.md](docs/TEST_REPORT.md) for observed results.

## 0.1.1 (security hardening preview)

- Bound directory entries, total file reads, YAML depth and node count, and baseline size.
- Reject known links, hard links, special files, unsafe paths and malformed or duplicate baseline keys.
- Scan UTF-8 files independent of extension, redact unsafe paths, and add strict warning handling.
- Pin CI actions, disable persisted checkout credentials, add OS matrix and Dependabot configuration.
- Add regression tests. The historical Windows hard-link classification failure is corrected in 0.1.2.

## 0.1.0 (development preview)

- Added read-only skill metadata validation and basic secret-pattern checks.
- Added deterministic SHA-256 manifest creation and comparison.
- Added three original review workflows, local tests, and a proposed GitHub Actions workflow.
