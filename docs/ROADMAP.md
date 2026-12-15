# Roadmap

## Implemented for the 0.2.0 preview

- Local review for six metadata profiles, installed locations and bounded in-memory ZIP files.
- Static script indicators, safe output, self-contained HTML, compatible baselines, portable Python application and Thai macOS launcher.
- Composite Action for use from a trusted, pinned revision. See the [workflow runs](https://github.com/moscamara/hermes-agent-skills-toolkit/actions/workflows/ci.yml) for each revision.

## Implemented for the 0.1.4 preview

- Fresh constructed environments and a fixed-task standard-library launcher for documented maintainer tasks.
- Credential-safe process startup, system executable selection, temporary storage and failure reporting.
- Publication-surface review extending to accessible Actions logs, PR/comment content and reachable history.
- Explicit separation between code checks, account permissions and host/provider credential security.

## Implemented for the 0.1.3 preview

- Bounded static directory and metadata inspection, portable paths, redacted findings and strict checks.
- Descriptor-anchored traversal where supported, portable identity checks elsewhere, and explicit concurrent-change limits.
- Baseline structure checks before JSON allocation, serialized-size enforcement and deterministic byte-content comparison.
- Python 3.11–3.15 and cross-platform CI, strict distribution validation and offline installed-package smoke tests.
- Version/hash-locked dependencies, pinned actions, recurring runtime/toolchain audits and tracked-source secret checks.
- Documented adversarial reproductions, historical source review and remaining limitations.

Actual outcomes are in [TEST_REPORT.md](TEST_REPORT.md); implementing a check does not establish that its latest run passed.

## Next, driven by real use

- Test discovery and use in named Hermes and Codex versions; publish versions and reproducible examples.
- Broaden compatibility fixtures against the public skill specification.
- Gather feedback on conservative filename rules, false positives and useful missing checks.
- Consider SARIF or configurable policy only when a concrete integration needs it.
- Obtain independent human security review before treating the scanner as a significant production security gate.
- Consider an immutable-snapshot integration if a real workflow needs concurrent-tree assurance. Repeated metadata checks alone cannot provide it.

The project remains an early development preview. No external users, impact metrics or production-readiness claims are implied.
