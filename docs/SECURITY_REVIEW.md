# Pre-publication security review — 2026-12-14

## Scope and conclusion

This maintainer-assisted, AI-assisted review starts from `06706bdde96eab7a5e3765d11188c34d51098604` (v0.1.1) and covers the v0.1.2 corrections, tests, packaging, GitHub Actions and reachable repository history. It is not an independent human audit, penetration test, certification or Codex Security Cloud scan.

The confirmed source issues below are fixed. Publication readiness is for a **development preview with the documented static-tree scope**. The observed verification results and the final CI gate are recorded in [TEST_REPORT.md](TEST_REPORT.md).

## Confirmed findings and corrections

| ID | Finding | Correction and verification |
|---|---|---|
| SG-07 | Malformed explicit YAML tags could raise native parser exceptions, terminate the scan and expose input through a traceback. | Validate mapping node types and normalize malformed scalar/collection errors into redacted findings. Regression cases cover bool, int, float, timestamp, map and set; a synthetic token is never emitted, and a second file is still inspected. |
| SG-08 | A token after an underscore in a filename could evade a word-boundary pattern and appear in the manifest. | Recognize the demonstrated prefix forms; reject and redact their paths. Test all commands, text matches and benign long task/risk filenames. |
| SG-09 | Windows could detect a hard link during the authoritative file read but classify it as a generic read error. The old CI run failed. | Preserve a dedicated unsafe-file exception and report `non-regular-file`. Both pre-open and descriptor checks remain intact; retain the real hard-link regression. |
| SG-10 | Scanning a single skill folder incorrectly compared its name with an empty relative parent name. | Pass the actual folder name separately from the relative report path. Test a valid and an invalid name at a single-skill root. |
| SG-11 | Non-strict manifest generation silently discarded warnings about exclusions and unscanned binary content. | Emit findings on stderr while keeping stdout machine-readable. Strict mode refuses to emit a baseline when warnings exist. |
| SG-12 | Installation and packaging were not tested independently of the checkout. | Build a source archive, build its wheel, verify metadata/license/contents, and install the wheel in a fresh environment outside the source tree. Check import origin, CLI, changes and redaction. |

The v0.1.1 entry/byte/metadata budgets, duplicate-key rejection, special-file rejection and read-only workflow permissions are retained. Unicode control/format/surrogate/line-separator paths are now rejected while normal Unicode filenames remain supported.

## Repository and supply-chain review

The pre-change historical inventory contains seven reachable commits: three main-branch commits, two Dependabot branch commits and two GitHub-generated PR merge commits. All five unique trees were complete, all parents were accounted for, and all 30 unique file blobs (58,592 bytes) were verified against their Git blob IDs before scanning. Paths, commit messages and the seven observed refs were included. The new candidate source was scanned separately. This does not cover unreachable/dangling objects, deleted remote refs, or unrelated accounts.

Detect-secrets 1.5.0 ran with all 27 default detectors, credential verification disabled, and inline allowlist filtering disabled for the history scan. There were no content or commit-message findings. Metadata/ref entropy hits were individually matched to known Git object IDs or audit-generated digests; none remained unresolved. Supplemental project-pattern checks also found no matches in that historical corpus. Newly added source is checked separately.

The implementation candidate source snapshot contains 23 release files and was separately scanned with detect-secrets using the same 27 detectors and no inline allowlist suppression: zero findings. A subsequent documentation-only update records the completed CI evidence and reporting instructions.

Bandit 1.9.4 reported three findings across all Python files, with no parse errors or skipped checks. B506 flags `yaml.load(..., Loader=UniqueLoader)`; this is a reviewed false positive because `UniqueLoader` directly subclasses `yaml.SafeLoader` and unsafe object tags are regression-tested. B404 and B603 are Low findings for the distribution verifier's intentional subprocess import and invocation: it runs this project's trusted build/test commands with argument lists, no shell and a 180-second timeout. Candidate skill content is never executed. No rule suppression was added, and Bandit's raw exit code remains 1; these are reviewed findings, not an automated clean pass.

Runtime PyYAML is pinned to the tested 6.0.4 version. Build/backend/audit tool versions are pinned, GitHub Actions use reviewed full commit IDs, checkout credentials are not persisted, and the workflow token has only read access to repository contents. The strict runtime advisory audit derives its package list from pip's actual clean-wheel installation report. Advisories can change after a passing run.

The included source/workflow documents contain no vendored third-party asset bundle. The existing MIT license and maintainer copyright are retained. Historical authors use GitHub noreply email addresses. Automated scanning is not proof of ownership or absence of every kind of private information.

## Residual limits

- Inspect only a static staged directory with trusted ancestors. Concurrent ancestor replacement, bind mounts and hostile filesystems are outside the supported threat model. This tool does not sandbox execution.
- A small pattern set cannot detect every secret or private record. Encoded/unknown credentials, malicious prompts and malicious code can pass. Do not publish unreviewed candidate logs.
- Warnings indicate incomplete text inspection; release checks should use `--strict`. Skipped dependency/VCS directories must be reviewed separately.
- A content manifest does not authenticate origin or cover permissions, ownership or ACLs. Keep the baseline outside the candidate tree and protect it independently.
- Hermes format compatibility was inspected statically against official documentation. No live agent loading or execution was performed.
- Before promoting this project for production security decisions, obtain independent human review and integration evidence. Those claims are outside this public development preview.

## Publication operation

Enable a private security-reporting channel when making the repository public and follow [SECURITY.md](../SECURITY.md). Publishing the source does not by itself establish production suitability or eligibility for any sponsorship program. Repository visibility and release creation are separate maintainer decisions.
