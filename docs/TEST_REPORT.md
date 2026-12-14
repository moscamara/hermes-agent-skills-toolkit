# Verification report — v0.1.2 development preview

Review date: 2026-12-14.

## Previous result corrected

The historical v0.1.1 workflow at `06706bdde96eab7a5e3765d11188c34d51098604` did not pass on every platform. [Run 49275508285](https://github.com/moscamara/hermes-agent-skills-toolkit/actions/runs/49275508285) passed its Linux and macOS jobs but failed the Windows hard-link classification test. It must not be cited as an all-platform pass.

## Local results

Environment: Linux, Python 3.12.16. The source tests initially ran with PyYAML 6.0.3; final distribution and runtime checks use the pinned PyYAML 6.0.4.

- Source unit tests: 37 test methods, including malformed YAML/redaction, single-directory roots, prefixed credentials, manifest warnings, baseline validation and filesystem limits.
- Bundled strict check: 3 skills, 3 files, zero findings.
- Independent adversarial probes: 169 explicit YAML tag/node-shape combinations without uncaught exceptions after the fix; 21 malformed baseline cases rejected; exact-byte hashing and deterministic manifests checked.
- Clean installed-wheel checks: entry point and import origin, metadata version consistency, strict check, baseline creation, unchanged/changed verification and synthetic secret redaction.
- Dependency advisories: pip-audit 2.10.1 reported zero known vulnerabilities for the resolved runtime dependency PyYAML 6.0.4. A separate local environment audit of 33 runtime/build/audit packages also reported zero, with no skipped packages.
- Repository history: all 30 unique blobs across the seven observed reachable commits were verified and scanned; no unresolved secret findings. See [SECURITY_REVIEW.md](SECURITY_REVIEW.md) for scope and false-positive triage.
- Current source: detect-secrets 1.5.0 scanned the 23 release files with 27 detectors and no inline allowlist suppression; zero findings.
- Static Python review: Bandit 1.9.4 reported B506 for the safe custom YAML loader and two Low subprocess findings in the trusted distribution test. All three were reviewed with no unresolved issue, parse error or skipped check; no rules were suppressed. The raw scanner result is not an automated clean pass.

## Remote CI gate — passed

The v0.1.2 implementation at [`1212edf83860cd791a890c8317797418cf6f4b7a`](https://github.com/moscamara/hermes-agent-skills-toolkit/commit/1212edf83860cd791a890c8317797418cf6f4b7a) passed all five jobs in [run 49278020339](https://github.com/moscamara/hermes-agent-skills-toolkit/actions/runs/49278020339). Completed job logs were inspected, including exact test outcomes and dependency-audit output. This report is a documentation follow-up to that tested implementation; no scanner, test, dependency or workflow changes were made in the follow-up.

Every job builds a source distribution and wheel, runs the installed-wheel check outside the checkout, executes the unit tests and checks all bundled skills strictly. The Ubuntu/Python 3.12 job also runs the strict runtime advisory audit.

| Runner | Actual Python | Unit tests | Build and installed-wheel smoke | Bundled strict check |
|---|---|---|---|---|
| Ubuntu | 3.10.22 | 37 passed, 0 skipped | Passed | 3 skills, 0 findings |
| Ubuntu | 3.12.16 | 37 passed, 0 skipped | Passed | 3 skills, 0 findings |
| Ubuntu | 3.13.18 | 37 passed, 0 skipped | Passed | 3 skills, 0 findings |
| macOS | 3.13.17 | 37 passed, 0 skipped | Passed | 3 skills, 0 findings |
| Windows | 3.13.17 | 36 passed, 1 skipped | Passed | 3 skills, 0 findings |

The Windows hard-link regression explicitly passed. Only `test_fifo` skipped, with the reason `FIFO unavailable`; the other four jobs had no skips. There are 37 distinct test methods, not 185 distinct tests. The matrix produced 184 passed executions and one expected skip.

The Ubuntu/Python 3.12 runtime audit passed for the actual resolved dependency `PyYAML==6.0.4`, with no reported known vulnerabilities. The other jobs intentionally do not duplicate that advisory lookup.

**Decision:** no unresolved blocker was found for publishing the inspected implementation as a development preview within the documented scope. This decision does not itself change repository visibility or create a release.

## Not established by these checks

No live Hermes/Codex skill execution, independent human security audit, penetration test, production certification or external adoption is claimed. The findings apply to the inspected source, captured history and resolved dependency versions at the time of review. See the workflow for repeatable commands and [CONTRIBUTING.md](../CONTRIBUTING.md) to reproduce them.
