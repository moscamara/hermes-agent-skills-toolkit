# Verification report for the 0.2.0 local candidate

Local review on 15 December 2026 in Australia/Adelaide, based on the v0.1.4 source at `fae496cc6324dbaa5e57025cf56ef733c0422ba3`. These checks concern the local candidate. The earlier hosted workflow records below apply only to their stated revisions.

| Local check | Observed result |
| --- | --- |
| Full suite on macOS 27.3 ARM64, Python 3.14.4 | 223 passed, 3 platform skips, 0 failures or errors across 226 test methods |
| Strict review of bundled examples | 3 skills, 3 files, zero findings |
| Isolated source inventory check | 59 indexed files in a disposable copy matched the checkout bytes, zero detected secrets, no credential verification |
| Package verification | Offline build, wheel and sdist validation, new virtual environment outside the checkout, CLI import, baseline, redaction and installation checks passed |
| Runtime and maintenance advisory checks | No known advisories returned for 1 runtime package and 35 locked tooling versions. Scopes overlap and advisory data changes over time. |
| Pure Python portable CLI | The same subset of 139 tests ran on each of Python 3.11.15, 3.12.4, 3.13.5 and 3.14.4. Each run passed 137 with two platform skips. These overlap with the full suite. |
| macOS package | Fresh native ZIP extraction preserved the executable launcher. The checksums, six metadata profiles, Thai paths with spaces, sample comparison, no-overwrite protection and menu options 0–4 worked using scripted Terminal input and a synthetic home. |

The full suite skipped Linux descriptor accounting, native Windows Job Object assignment failure and a case-variant collision check on the case-aliasing local filesystem. The portable subset omits the Windows process module. Native ZIP and Git archives passed strict review. macOS resource sidecars from ditto were reported as uninspected metadata and strict mode rejected those warnings. A same-version installation was also compared with the scanner source, byte for byte.

Local Chrome displayed the synthetic offline HTML outcomes, including a changed path and the folder summary for blocked results. Expanding and collapsing a finding worked. The optional action's review logic and command-line entry point were tested locally. No actual candidate instructions were executed. The checks have no dependency on a running agent.

### Scope of the local checks

For hosted Linux, Windows, macOS and Python 3.15 results, see the [workflow runs](https://github.com/moscamara/hermes-agent-skills-toolkit/actions/workflows/ci.yml) and the [release notes](https://github.com/moscamara/hermes-agent-skills-toolkit/releases/tag/v0.2.0). The local verification did not cover Apple signing or notarization, live host compatibility or an independent security audit. Launching a downloaded file under a particular Gatekeeper policy was not tested. The local checks do not establish universal detection coverage or safety. Reports from real user installations are private and excluded from the project.

---

## Historical verification for the v0.1.4 credential hardening preview

### Pre-publication checks after b1a6d177

Two additional tests cover forced inclusion of credential files and incomplete, duplicate or substituted scanner inventories. The updated Linux run passed 163 of 164 methods with the Windows-only skip. Strict bundled inspection found no issues in three skills. A new full Bandit scan reported the same 14 reviewed warnings described below. See [Actions](https://github.com/moscamara/hermes-agent-skills-toolkit/actions) for the status attached to each revision.

## Earlier v0.1.4 verification

Review date: 2026-12-15 (Australia/Adelaide). This revision starts from 5f4273ad3d37a66452525c2b29b8bd187a9e5892. It adds constructed maintainer environments, a fixed-task standard-library launcher, private temporary storage, fixed system Git discovery and redacted failure boundaries. Account controls and publication exposure are reported separately in [CREDENTIAL_SECURITY.md](CREDENTIAL_SECURITY.md) and [PUBLICATION_EXPOSURE.md](PUBLICATION_EXPOSURE.md).

Implementation commit [25a80f6fa56983a963b292618a65e6c5afe27661](https://github.com/moscamara/hermes-agent-skills-toolkit/commit/25a80f6fa56983a963b292618a65e6c5afe27661) passed all seven jobs in [run 49332748566](https://github.com/moscamara/hermes-agent-skills-toolkit/actions/runs/49332748566). All seven actual logs were inspected. The fixed-task launcher ran 162 distinct methods; this count includes the finite Windows phase-protocol regression and native-profile token lifecycle/bounds regression.

| Runner | Python series | Passed | Expected skips | Total methods |
|---|---|---:|---:|---:|
| Ubuntu | 3.11 | 161 | 1 | 162 |
| Ubuntu | 3.12 | 161 | 1 | 162 |
| Ubuntu | 3.13 | 161 | 1 | 162 |
| Ubuntu | 3.14 | 161 | 1 | 162 |
| Ubuntu | 3.15 | 161 | 1 | 162 |
| macOS 15, ARM64 | 3.15 | 159 | 3 | 162 |
| Windows Server 2025, x64 | 3.15 | 154 | 8 | 162 |

These are **162 distinct test methods**, executed seven times: **1,118 passed executions and 16 expected skips**, with no failed test and no required capability missing. Every job passed clean hash-locked dependency setup, offline build, complete distribution validation, installed-wheel checks outside the checkout and strict inspection of 3 skills / 3 files / zero findings. Ubuntu/Python 3.12 additionally verified all 39 indexed source files with zero detected secrets and audited one runtime package plus all 35 locked tooling versions with zero known vulnerabilities and no omitted packages. Runtime and tooling scopes overlap.

Linux skips only the native Windows Job Object assignment-failure test. macOS additionally skips Linux descriptor accounting and a case-variant collision fixture on its case-aliasing filesystem. Windows skips Linux descriptor accounting, three descriptor-relative traversal fixtures, two FIFO fixtures, POSIX change-time semantics and the case-variant collision fixture. Windows Job Object cleanup, hard-link protection and portable file/archive regressions executed; hard-link unavailability is a failure, not an accepted skip.

### Native Windows correction and proof

The initial credential-hardening [run 49329068377](https://github.com/moscamara/hermes-agent-skills-toolkit/actions/runs/49329068377) passed six jobs but failed the Windows build. The Boolean-only probe in [run 49331316386](https://github.com/moscamara/hermes-agent-skills-toolkit/actions/runs/49331316386) then showed that imports, the guarded reader and nested Job Objects worked, while temporary-base discovery inside the clean child failed. These earlier runs are not represented as successful release gates.

The corrected implementation obtains the profile root through an explicit process TOKEN_QUERY handle, bounds its buffer, validates the returned local path, attempts token closure in finally and fails closed if cleanup reports an error. Fresh private working directories are created under that native parent without restoring caller HOME or credential values. The successful Windows run reports all six probe phases true: packaging availability, build availability, temporary-base existence, separation from the clean HOME, private-directory creation and nested bounded-process success. The guarded reader passed; only st_ctime_ns differed between path and descriptor metadata, as expected from the prior compatibility correction.

### Local and static-analysis evidence

The final implementation also completed the fixed-task suite locally on Linux: 161 passed and one expected Windows-only skip. Bundled inspection reported 3 skills / 3 files / zero findings, and the staged 39-file snapshot passed the source gate. Earlier in this revision a fresh local environment installed the unchanged locks offline with required hashes, and actual build, verify and install tasks exited 0. The local online setup failed closed because DNS resolution was unavailable; clean online setup and current advisory queries subsequently succeeded in native CI. No proxy or credential fallback was introduced.

Bandit 1.9.4 coverage includes all 14 Python files, with the two changed Windows-fix files refreshed against the completed full scan. Findings remain 14: 0 High, 2 Medium and 12 Low, with no parse errors, skipped checks or suppressions. The two Medium findings are B506 on the reviewed SafeLoader subclass and B108 on the explicit /tmp parent used with securely created unique TemporaryDirectory children. Low findings concern intentional subprocess tooling/synthetic tests and deterministic fixture randomness. Each finding was reviewed, with none unresolved in the stated scope. The raw scanner exit remains 1.

The independent publication-exposure workstream records its exact baseline, incremental commits, logs, raw detector counts and individual Git-identifier classifications in [PUBLICATION_EXPOSURE.md](PUBLICATION_EXPOSURE.md). It is not represented as a zero-finding raw scan or an independent human audit. Real credentials were not requested, retrieved or verified.

This report records the verified implementation commit. A documentation-only successor does not change its Python, tests, dependencies or workflow. Such a successor still runs the full CI and source gate; consult its attached Actions result for the exact final documentation snapshot.

## Historical v0.1.3 verification

Review date: 2026-12-14. Starting implementation: `76a0a21fd93aa13f763bfe3963b774aaff4e848a` (v0.1.2).

## Local verification

Environment: Linux, Python 3.12.16, PyYAML 6.0.4. Build/audit tools were installed from the reviewed hash locks; the build installer is pip 26.3.1.

| Check | Observed result |
|---|---|
| Unit and adversarial regressions | 140 test methods: 139 passed, 1 Windows-only skip on Linux. |
| Bundled strict inspection | 3 skills, 3 files, zero findings; contents were not executed. |
| Source gate integration | Clean source passes; an inline-allowlisted synthetic token blocks; index/worktree mismatch and token-like filenames reject without exposing values. |
| Import/executable isolation | Root/scripts shadow modules stay inert under the isolated entrypoint; Git is resolved outside candidate paths. |
| Process bounds | Combined stdout/stderr cap, timeout, ordinary descendant cleanup, inherited-pipe cleanup and reader-thread cleanup pass on Linux. Native Windows Job Object assignment-failure and descendant cleanup also pass in the remote run below. |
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

## Remote CI gate — all seven jobs passed

Implementation commit [1d2b2246f021deefaef10bcc498a83caaed701f9](https://github.com/moscamara/hermes-agent-skills-toolkit/commit/1d2b2246f021deefaef10bcc498a83caaed701f9) passed [run 49295953298](https://github.com/moscamara/hermes-agent-skills-toolkit/actions/runs/49295953298). All seven completed job logs were read, including test counts, skip reasons and the build/install checks. This report records that implementation; a documentation-only successor does not change its Python, test, dependency or workflow files. Consult the repository's Actions page for the result attached to a later commit.

| Runner | Actual Python | Passed | Expected skips | Total methods |
|---|---|---:|---:|---:|
| Ubuntu | 3.11.18 | 139 | 1 | 140 |
| Ubuntu | 3.12.16 | 139 | 1 | 140 |
| Ubuntu | 3.13.18 | 139 | 1 | 140 |
| Ubuntu | 3.14.10 | 139 | 1 | 140 |
| Ubuntu | 3.15.2 | 139 | 1 | 140 |
| macOS 15.8.3, ARM64 | 3.15.2 | 137 | 3 | 140 |
| Windows, x64 | 3.15.2 | 132 | 8 | 140 |

These are **140 distinct methods**, executed seven times: **964 passed executions and 16 expected skips**, with no failed test. The macOS runner reported build 24H241 and image macos-15-arm64 version 20261207.0585.1; its identity is observed rather than inferred from the workflow label.

Every job passed hash-locked dependency installation, an offline isolated build, complete distribution validation, installed-wheel checks outside the checkout and strict inspection of 3 skills / 3 files / zero findings. Ubuntu/Python 3.12 additionally logged zero known vulnerabilities and zero skipped packages for both the runtime audit and all 35 locked tooling versions, plus 35 tracked source files with no detected secrets. The runtime/tooling audit scopes overlap.

The Windows synthetic fixture observed a difference only in st_ctime_ns between path and descriptor metadata, while the guarded reader returned the correct synthetic bytes. Job Object assignment-failure cleanup, descendant timeout cleanup and inherited-pipe cleanup explicitly passed. No real credential or candidate skill execution was used as a fixture.

### Expected platform skips

| Platform | Skipped tests and reasons |
|---|---|
| Each Ubuntu job | test_windows_job_assignment_failure_is_closed: Windows Job Objects are unavailable. |
| macOS | test_actual_fd_bound_includes_scandir_duplicates: Linux descriptor accounting is unavailable; test_windows_job_assignment_failure_is_closed: Windows only; test_portable_path_collisions_fail_closed: the filesystem aliases case variants. |
| Windows | test_actual_fd_bound_includes_scandir_duplicates: Linux descriptor accounting is unavailable; test_anchored_child_swap_before_open_rejected, test_anchored_parent_swap_cannot_redirect_file_open and test_anchored_root_swap_rejected: descriptor-relative traversal is unavailable; test_fifo_rejected_without_opening and test_fifo: FIFOs are unavailable; test_posix_same_size_rewrite_with_restored_mtime_rejected: POSIX change-time semantics are unavailable; test_portable_path_collisions_fail_closed: the filesystem aliases case variants. |

These skips are explicit platform limitations, not tests counted as passing. Portable filesystem checks and raw ZIP-name regressions execute on Windows.

### Corrections found by earlier native runs

| Run | Observed outcome and follow-up |
|---|---|
| [49290299456](https://github.com/moscamara/hermes-agent-skills-toolkit/actions/runs/49290299456) | YAML validation failed before any job executed. Colon-bearing commands were moved to block scalars. |
| [49290775292](https://github.com/moscamara/hermes-agent-skills-toolkit/actions/runs/49290775292) | All five Ubuntu jobs passed. macOS exposed a temporary-path alias assumption in a test. Windows exposed the stat/fstat timestamp semantic difference described in the security review. Both were corrected. |
| [49292913968](https://github.com/moscamara/hermes-agent-skills-toolkit/actions/runs/49292913968) | All five Ubuntu jobs completed 138 methods: 137 passed and one expected skip each. Windows passed its native metadata probe, reader, build and installed-wheel checks, then exposed raw ZIP filename normalization and a CRLF-expanded exact-byte fixture. Both were corrected. The run was superseded and cancelled; macOS did not execute. |
| [49294686298](https://github.com/moscamara/hermes-agent-skills-toolkit/actions/runs/49294686298) | All seven jobs ultimately succeeded, completing 140 methods each with the same platform skip counts as above. The delayed macos-latest job ran on macOS 26.7.3 ARM64, build 25G342, with Python 3.15.2. It completed while the explicit macos-15 runner change was already in flight. |

The current matrix retains the explicit macos-15 ARM64 label. The preceding macOS 26 result is additional observed coverage of the same Python/test code, not a claim that every future runner image is tested.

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
