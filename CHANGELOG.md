# Changelog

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
