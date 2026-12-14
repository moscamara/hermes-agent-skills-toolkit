# Security review — v0.1.4 development preview

## Credential hardening follow-up — 2026-12-15

This follow-up starts at commit 5f4273ad3d37a66452525c2b29b8bd187a9e5892. It addresses automatic credential inheritance in maintainer tooling and separately reviews publication surfaces and external account-setting limitations. See [CREDENTIAL_SECURITY.md](CREDENTIAL_SECURITY.md) and [PUBLICATION_EXPOSURE.md](PUBLICATION_EXPOSURE.md) for the exact boundaries and evidence.

| ID | Confirmed behavior or review gap | Correction |
|---|---|---|
| SG-26 | Maintainer subprocesses copied most caller environment variables, allowing unrelated exported keys and proxy credentials to reach trusted tools. | Construct environments without copying caller variables, with fresh home/config/cache/netrc state. Apply the same policy to venv/ensurepip bootstrap and reviewed tool descendants. |
| SG-27 | Caller PATH and temporary-location settings could still influence executable selection or parent snapshot/smoke storage. | Fixed system Git candidates, native Windows OS folder discovery and explicit OS-rooted private temporary directories. Synthetic tests poison each former input before initial lookup. |
| SG-28 | Verifier argparse/I/O failures and child-process failure messages could reproduce supplied arguments, private paths or raw diagnostics. | Constant-program redacted parser, generic CLI failure boundary and bounded child capture with no raw diagnostic echo. |
| SG-29 | Cleaning only child environments left the initial verifier imports, direct pip/audit commands and Python site startup outside that policy. | A fixed-task standard-library launcher requires python -I -S, constructs the environment before starting reviewed tools, and accepts no arbitrary command or extra arguments. CI and documented maintainer commands use the same entry point. |
| SG-30 | Native Windows build failed closed when shell-based user-folder discovery ran inside the new clean environment. A finite diagnostic probe confirmed that dependency imports, the guarded reader and nested process control worked, while temporary-base discovery failed. | Query the native profile directory with an explicit process TOKEN_QUERY handle, validate bounded output, attempt token closure in finally and fail closed on cleanup error. Create fresh random work children there while retaining isolated HOME/config values. Preserve the Boolean-only native phase probe and add synthetic query/buffer/path/cleanup regressions. Actual native completion is recorded in TEST_REPORT.md. |

These are verified credential-handling and disclosure boundaries, not evidence that a real credential was stolen. Real key values were neither inspected nor verified against providers. The launcher is not a host filesystem/keychain/network sandbox. Account protection and provider-side credential permissions remain separate controls; branch protection is not claimed active when GitHub reports it disabled.

## Earlier v0.1.3 review

Review date: 2026-12-14.

## Scope and interpretation

This second maintainer-assisted, AI-assisted review starts from v0.1.2 commit `76a0a21fd93aa13f763bfe3963b774aaff4e848a`. It covers the CLI, hostile metadata/baseline inputs, filesystem reads, distribution validation, CI, dependency locks and source-secret checks. The previous captured history was extended and rescanned. It is not an independent human audit, penetration test, certification or Codex Security Cloud scan.

The intended release remains a **development preview for a static, separately staged tree**. Tests of individual race defenses do not establish safety for a concurrently writable tree. Actual final test and CI results are recorded in [TEST_REPORT.md](TEST_REPORT.md).

## Findings and corrections

| ID | Confirmed behavior or review gap | Correction and evidence |
|---|---|---|
| SG-13 | In v0.1.2, replacing a checked root/child directory with a symlink between path operations could read outside the selected tree. This required concurrent mutation, which was outside the old documented model. | Capable POSIX traversal now uses open directory descriptors, no-follow opens and identity checks. Other platforms use repeated portable checks. Regressions deterministically replace roots, children and parents at read boundaries. Links, special files, hard links and observed device crossings fail closed. The static-tree requirement remains. |
| SG-14 | A 3,949,793-byte wrong-schema JSON baseline expanded into hundreds of thousands of objects before schema validation. Under a 128 MiB address-space cap, MemoryError escaped the old CLI. | A quote/escape-aware flat-structure preflight bounds object depth, count and entries before JSON parsing. Numeric parsing accepts only the supported format value. The same payload now exits 2 without emitting a baseline. |
| SG-15 | A valid tree with long Unicode paths could generate a 5,134,014-byte manifest successfully although the verifier rejects baselines above 4,000,000 bytes. Platform newline/encoding expansion could also change the written size. | Validate the exact serialized bytes including the final newline, emit ASCII/LF bytes directly, and leave stdout empty on an oversized manifest. Boundary and encoding regressions verify round-trip behavior. |
| SG-16 | YAML escapes could produce surrogate, NUL, escape or bidirectional-format characters after parsing and still pass metadata checks. | Inspect decoded strings recursively, including keys and nested collections, while preserving normal Unicode and tab/CR/LF text. Invalid values yield a generic metadata finding. |
| SG-17 | Argparse errors could echo a synthetic secret supplied as an invalid argument. | Fixed program labels and generic argument errors avoid reproducing arbitrary argv values or terminal control sequences. All CLI commands retain machine-readable, redacted findings. |
| SG-18 | Differently cased skill filenames could bypass metadata validation in a collection with another valid skill. Filenames also lacked an explicit cross-platform alias policy. | Inspect case-insensitive matches and require exact SKILL.md spelling. Reject reserved names, invalid portable characters, trailing dots/spaces and case/Unicode-normalization collisions. This portability policy is conservative; it is not evidence of a demonstrated Windows device exploit. |
| SG-19 | The old distribution verifier allowed unexpected archive contents or dependency metadata rather than binding the complete artifact to reviewed source. | Validate exact file sets and bytes, metadata fields, dependency graph, entry point and every wheel RECORD hash/size before installation. Inert fixtures with extra .pth files, dependencies, links, collisions or altered metadata are rejected without installing them. |
| SG-20 | Version pins did not constrain downloaded artifact bytes, and recurring advisory coverage focused on runtime dependencies. | Universal SHA-256 locks, binary-only downloads, verified wheelhouses, offline isolated builds and hash-constrained installations now cover the runtime and build/audit tooling. The smoke environment also uses the pinned installer. |
| SG-21 | Reviewing the new source gate found import shadowing, index/worktree mismatch, output limits applied only after execution, and an uncontrolled default worker pool. | Explicit reviewed helper imports, isolated Python startup, exact indexed Git-blob checks, bounded concurrent output capture and a serial pinned scanner address these issues. No candidate Python file is imported. These were corrected during development of the new gate. |
| SG-22 | Bare Git command resolution and inherited Git environment overrides could select a different executable or index in some environments. | Resolve an absolute Git executable from trusted absolute search paths, exclude candidate directories, remove Git overrides and validate the repository root. Synthetic regression cases cover selection and scope; no native Windows exploit is claimed. |
| SG-23 | Archive readers could allocate central-directory or PAX metadata before checking entry counts; a single large gzip read also caused unnecessary transient allocation. | Preflight archive metadata and use bounded chunked decompression before constructing high-level archive objects. Regressions use inert oversized metadata and retain compatibility with the pinned builder. |
| SG-24 | Native Windows CI rejected legitimate files because CPython path stat and descriptor fstat can give different meanings to ctime for the same file. | Keep full path-to-path and descriptor-to-descriptor checks, while matching compatible identity/size/mtime/link/birthtime fields across APIs. Missing or malformed identity still fails closed. A native synthetic fixture and targeted mutation regressions verify this distinction. |
| SG-25 | ZipInfo could normalize a raw backslash to a separator on Windows or truncate a raw NUL before the verifier applied its path policy. | Decode and validate raw central-directory names before constructing ZipInfo, using the declared UTF-8 or CP437 encoding. Directly constructed inert headers prove backslash/NUL rejection under both separator settings and reject malformed UTF-8. This was a raw-name policy bypass, not a demonstrated traversal or code-execution exploit. |

Earlier v0.1.2 fixes remain: safe handling of malformed explicit YAML tags, redaction of prefixed token-like paths, Windows hard-link classification, single-skill root naming and visible manifest warnings.

The Windows timestamp compatibility issue is documented in [CPython issue 157671](https://github.com/python/cpython/issues/157671). Cross-API ctime equality is inappropriate on affected versions; this does not justify removing ctime comparison between observations from the same API. A separate macOS test-fixture correction compares resolved fixture identity for the system's /var versus /private/var alias, while still requiring the exact same absolute cwd and Git -C argument. Production root links remain rejected.

## Measured resource reproduction

On Linux with Python 3.12.16 and PyYAML 6.0.4, each JSON experiment used a fresh child process and the same 3,949,793-byte payload. The address-space cap was set after importing the reviewed scanner module; peak RSS includes the child's lifetime.

| Version | Address-space cap | Result | Peak RSS |
|---|---|---|---|
| 0.1.2 | 128 MiB | MemoryError escaped the CLI | 103,436 KiB |
| 0.1.2 | 192 MiB | Normal schema rejection, exit 2 | 167,472 KiB (about 163.5 MiB) |
| 0.1.3 | 128 MiB | Preflight rejection, exit 2 | 20,912 KiB (about 20.4 MiB) |
| 0.1.3 | 192 MiB | Preflight rejection, exit 2 | 20,912 KiB (about 20.4 MiB) |

These are measurements for this payload and environment, not a portable memory guarantee. Regression tests assert rejection before the JSON object decoder is called, rather than relying on a timing threshold.

## History and credential scope

The refreshed historical corpus contains nine captured commits and seven complete unique trees: the previous seven-commit inventory plus both v0.1.2 commits. All parent relationships are accounted for. All 49 unique file blobs, totaling 142,340 bytes, were checked against their Git blob IDs before rescanning.

The history scan inspected 61 text inputs covering those blobs, commit messages, paths, captured ref names and author/committer metadata. It used detect-secrets 1.5.0 with 27 detectors, credential verification disabled, no inline allowlist filter, and no lock/non-text/swagger filename exclusion. It reported zero findings. Current source is scanned separately; see the verification report.

The corpus includes previously captured PR merge refs that are no longer returned in the latest three-ref inventory. It is an explicitly captured historical scope, not a claim to inspect all dangling objects, deleted remote refs, unrelated accounts or every possible form of personal data.

The existing MIT license and maintainer copyright are retained. Historical authors use GitHub noreply addresses. No vendored asset collection was introduced. Automated scans do not establish ownership or licensing provenance for arbitrary future contributions.

## Supply-chain and CI controls

The dependency lock files constrain accepted artifact hashes and exact versions. The verifier compares source and wheel contents, checks generated metadata, and derives advisory input from the actual offline runtime installation report. Tooling audits include every version in the universal locks, including platform-conditional tools. Hashes protect identity relative to a reviewed lock; they are not signatures, upstream trust proofs or a guarantee against undiscovered vulnerabilities.

GitHub Actions are pinned by full commit ID. Checkout credentials are not persisted, workflow permissions are read-only, privileged pull-request triggers are absent, and scheduled CI repeats the checks. Build tools, tests and repository helpers execute reviewed code. This workflow does not make an arbitrary untrusted repository safe to build or test.

The source gate accepts only exact indexed regular UTF-8 files within its budgets. It checks copied bytes against indexed Git objects, rejects portable aliases, and scans a temporary snapshot in an isolated serial process. Output capture is bounded while produced and never printed verbatim. The broader detector set is for maintainer source review; the public SkillGuard CLI retains its smaller documented pattern set.

## Residual limits and review judgment

Historical v0.1.3 static analysis reported 12 Bandit findings: one Medium warning on the reviewed SafeLoader subclass and 11 Low findings for deliberate subprocess tooling/tests and deterministic synthetic data. Each was assessed without suppressing rules; none remained unresolved in that scope. The raw scanner exit was 1. The current v0.1.4 result is 14 reviewed findings (0 High, 2 Medium and 12 Low), documented in TEST_REPORT.md.

- **Static input remains necessary on every backend.** Active POSIX descriptor anchoring improves confinement; portable path checks do not provide identical atomic guarantees. Neither mode notices every change in an already completed subtree or creates an atomic snapshot.
- Trusted ancestors, a trusted interpreter/toolchain and ordinary local filesystems are assumptions. Same-device bind mounts, hostile filesystems and concurrently replaced trusted source/wheelhouses are outside scope.
- The process helper manages trusted tools and ordinary descendants. It is not an operating-system sandbox against a hostile executable that deliberately escapes process groups or races job assignment.
- Unknown/encoded credentials, personal information, malicious prompts and arbitrary malicious code may pass. Strict mode rejects incomplete text inspection but cannot prove benign behavior.
- A content baseline does not authenticate origin or cover modes, ownership or ACLs. A malicious baseline defeats the comparison.
- Some valid POSIX names are intentionally rejected for portability. Exact index checks intentionally reject CRLF/clean-filter differences; use an exact-byte checkout.
- No live Hermes/Codex execution, external adoption, independent human audit or production certification is established.

Enable private vulnerability reporting when the repository becomes public, following [SECURITY.md](../SECURITY.md). Repository visibility, release creation and eligibility for a support program remain separate from the technical results.
