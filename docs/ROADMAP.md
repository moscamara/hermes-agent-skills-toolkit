# Roadmap

## Implemented for the 0.1.2 preview

- Bounded static directory and metadata inspection, redacted findings and strict release checks.
- Strict baseline validation and deterministic byte-content comparison.
- Cross-platform test matrix, source/wheel build validation and installed-package smoke tests.
- Pinned dependencies and actions, scheduled dependency auditing and update proposals.
- A documented source/history review and clearly limited threat model.

Actual outcomes are recorded in [TEST_REPORT.md](TEST_REPORT.md); an implemented check is not evidence that its latest run passed.

## Next, driven by real use

- Test discovery and use in named Hermes and Codex versions; publish the tested versions and reproducible examples.
- Broaden compatibility fixtures against the public skill specification.
- Gather external feedback on false positives, useful credential formats and missing review rules.
- Consider SARIF output or configurable policy only when a concrete integration needs them.
- Obtain an independent human security review before promoting the scanner as a significant security gate.

The current project is an early development preview. No external users, impact metrics or production-readiness claims are implied.
