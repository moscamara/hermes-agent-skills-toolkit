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
- Static Python review: Bandit 1.9.4 reported one reviewed B506 false positive for the safe custom YAML loader; no suppression or claim of a perfectly clean tool report.

## Remote CI gate

The v0.1.2 implementation is being submitted to the five-job matrix. A final publication decision requires a successful run on the submitted head; results will be recorded here after execution. A configured matrix or a local pass is not evidence of remote success.

Every job builds a source distribution and wheel, runs the installed-wheel check outside the checkout, executes the unit tests and checks all bundled skills strictly. The Ubuntu/Python 3.12 job also runs the strict runtime advisory audit.

| Runner | Python |
|---|---|
| Ubuntu | 3.10 |
| Ubuntu | 3.12 |
| Ubuntu | 3.13 |
| macOS | 3.13 |
| Windows | 3.13 |

The FIFO test is expected to skip on Windows because that OS lacks `os.mkfifo`. Filesystem tests report any other OS limitations as explicit skips; a skip is not a passed test.

## Not established by these checks

No live Hermes/Codex skill execution, independent human security audit, penetration test, production certification or external adoption is claimed. The findings apply to the inspected source, captured history and resolved dependency versions at the time of review. See the workflow for repeatable commands and [CONTRIBUTING.md](../CONTRIBUTING.md) to reproduce them.
