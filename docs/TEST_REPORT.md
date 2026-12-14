# Verification report — v0.1.3 development preview

Review date: 2026-12-14. Starting implementation: `76a0a21fd93aa13f763bfe3963b774aaff4e848a` (v0.1.2).

## Local verification

Environment: Linux, Python 3.12.16, PyYAML 6.0.4. Build/audit tools were installed from the reviewed hash locks; the build installer is pip 26.3.1.

| Check | Observed result |
|---|---|
| Unit and adversarial regressions | 140 test methods: 139 passed, 1 Windows-only skip on Linux. |
| Bundled strict inspection | 3 skills, 3 files, zero findings; contents were not executed. |
| Source gate integration | Clean source passes; an inline-allowlisted synthetic token blocks; index/worktree mismatch and token-like filenames reject without exposing values. |
| Import/executable isolation | Root/scripts shadow modules stay inert under the isolated entrypoint; Git is resolved outside candidate paths. |
| Process bounds | Combined stdout/stderr cap, timeout, ordinary descendant cleanup, inherited-pipe cleanup and reader-thread cleanup pass on Linux. Native Windows Job Object behavior awaits Windows CI. |
| Distribution verification | Inert extra files/dependencies, altered RECORD/metadata, links, path collisions and archive-metadata amplification are rejected before installation. |
| Offline installation | Hash-verified build and runtime wheels; isolated build and installed-wheel smoke outside the checkout. Final CI rebuilds the submitted source. |
| Runtime advisories | pip-audit 2.10.1: PyYAML 6.0.4, zero known vulnerabilities, zero skipped packages. |
| Universal tooling advisories | 35 locked package versions, including conditional tools: zero known vulnerabilities, zero skipped packages. This scope overlaps the runtime audit. |
| Historical secret scan | 9 captured commits, 7 trees, 49 verified blobs (142,340 bytes); 61 inputs, 27 detectors, zero findings. |
| Current-source secret scan | 35 release files, zero findings with the pinned 27-detector configuration; no credential verification or inline allowlist suppression. The exact staged snapshot is also checked before submission. |

The only local skip is `test_windows_job_assignment_failure_is_closed`: Windows Job Objects are unavailable on Linux. There are 140 distinct methods, not 140 unique security vulnerabilities and not the sum of repeated matrix executions.

### Meaningful adversarial evidence

- Deterministic root/child/parent swaps exercise descriptor-anchored and portable filesystem paths. Tests cover hard-link changes, special files, missing identity, rewritten files, depth/entry limits, expired entries and handle cleanup.
- The 3,949,793-byte JSON amplification reproduction now rejects before object decoding. The fresh measured process used about 20.4 MiB peak RSS instead of about 163.5 MiB in the old normal-rejection case; see [SECURITY_REVIEW.md](SECURITY_REVIEW.md) for caps and method.
- A 5,134,014-byte serialized manifest is rejected with empty stdout. Exact boundaries, LF/ASCII bytes, Unicode paths, escapes and decoded metadata controls are covered.
- Raw backslash, NUL and invalid encoding in ZIP names are rejected before ZipInfo can normalize them. A 5,000-entry ZIP is rejected before ZipInfo allocation. A 5,000-key PAX fixture is rejected before tarfile metadata parsing. Local tracemalloc observations are about 59.9 KB and 316.6 KB respectively after preflight; these are fixture-specific Python allocations, not total-process memory guarantees.
- Native Windows behavior cannot be inferred from POSIX mocks; the CI matrix below is the release gate.

## Remote CI gate — pending final native correction

The initial v0.1.3 [run 49290299456](https://github.com/moscamara/hermes-agent-skills-toolkit/actions/runs/49290299456) stopped at YAML validation and executed no jobs; colon-bearing commands were moved to block scalars. The subsequent [run 49290775292](https://github.com/moscamara/hermes-agent-skills-toolkit/actions/runs/49290775292) passed all five Ubuntu jobs. macOS passed artifact checks but failed one temporary-path alias assumption in a test. Windows rejected legitimate input before building because of the stat/fstat timestamp semantic difference described in the security review. Those issues were corrected. The next [run 49292913968](https://github.com/moscamara/hermes-agent-skills-toolkit/actions/runs/49292913968) confirmed the Windows native fixture differed only in ctime, then passed its reader, offline build, artifact validation and installed-wheel smoke. Its unit step exposed a raw ZIP filename normalization bypass and a CRLF-expanded exact-byte fixture; both are corrected in this candidate. The five Ubuntu jobs passed 138 methods with one expected skip each. The macOS job was still queued when the next correction was prepared, so no macOS outcome is inferred from that run. A fresh complete native run is required.

The subsequent [run 49294686298](https://github.com/moscamara/hermes-agent-skills-toolkit/actions/runs/49294686298) passed all five Ubuntu jobs and Windows, including 140 methods, artifact checks, installed-wheel smoke and strict bundled inspection. Its macos-latest job remained queued without a runner. The matrix now uses GitHub's supported standard **macos-15 ARM64** image as an explicit alternate pool; this changes the tested OS major and does not claim a result for macOS 26.

The workflow defines seven jobs: Ubuntu Python 3.11, 3.12, 3.13, 3.14 and 3.15, plus macOS 15 ARM64 and Windows Python 3.15. This candidate does not treat that configuration as evidence of success. Completed job logs and exact skip counts will be recorded after the submitted commit runs.

Every job must build/validate distributions, pass installed-wheel checks outside the checkout, run unit tests and strictly inspect bundled skills. Ubuntu/Python 3.12 additionally audits runtime and all locked tooling versions and scans the tracked source snapshot.

## Static-analysis interpretation

Bandit 1.9.4 scanned all 12 Python files: **12 findings, comprising 0 High, 1 Medium and 11 Low**, with no parse errors, skipped checks or rule suppressions. All findings were individually reviewed with no unresolved issue within the documented scope. The raw exit code remains 1; this is a reviewed result, not an automated clean pass.

| Rule | Count | Review outcome |
|---|---|---|
| B506 | 1 Medium | The custom YAML loader directly subclasses SafeLoader, rejects aliases/duplicates and is exercised with unsafe tags and malformed constructors. Reviewed false positive. |
| B404 | 5 Low | Intentional subprocess imports in reviewed maintainer helpers and synthetic tests. Candidate skill code is not executed. |
| B603 | 5 Low | Controlled argument-list tool/test invocations without a shell; source-gate processes additionally have output/deadline/cleanup bounds. Not an arbitrary-executable sandbox. |
| B311 | 1 Low | Seeded random data creates deterministic synthetic credentials in tests. It is not used for authentication or real key generation. |

## Earlier evidence and limits

The v0.1.1 [run 49275508285](https://github.com/moscamara/hermes-agent-skills-toolkit/actions/runs/49275508285) failed a Windows hard-link classification test. It is not an all-platform pass. v0.1.2 corrected that issue; its final [run 49278769621](https://github.com/moscamara/hermes-agent-skills-toolkit/actions/runs/49278769621) passed all five then-configured jobs with 37 methods and one expected Windows FIFO skip.

This review does not establish live Hermes/Codex execution, independent human auditing, production certification, complete concurrent-tree protection or external adoption. Repository visibility remains a separate operation.
