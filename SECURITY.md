# Security policy

SkillGuard is a development preview for basic local inspection, with the limits documented in the README. It is not a sandbox, malware detector or comprehensive secret scanner.

## Reporting a vulnerability

Use GitHub's [Report a vulnerability](https://github.com/moscamara/hermes-agent-skills-toolkit/security/advisories/new) form when private reporting is enabled. If unavailable, open an issue containing only a request for a private channel. Do not include vulnerability details, exploits, credentials or personal data in that public issue.

Privately include the affected version or commit, a minimal synthetic reproduction, expected and actual behavior, impact, and suggested remediation. Revoke exposed credentials through their providers. Do not submit them as test cases.

The maintainer should enable GitHub private vulnerability reporting when the repository becomes public. Reports will be triaged, but no response-time guarantee is offered.

## Supported version

Fixes apply to the latest development version on the default branch. The current version is 0.1.4 and requires Python 3.11 or newer. Earlier previews contain issues or weaker controls documented in the changelog and should be updated before use. No maintenance branch is offered for earlier previews.

## Scope of a clean result

Inspection requires a static, separately staged tree with trusted ancestors. Descriptor-anchored traversal on capable POSIX systems improves active read confinement; portable checks elsewhere do not provide the same atomic guarantees. Neither backend creates an atomic snapshot. Changes in completed subtrees, hostile filesystems and same-device bind mounts remain outside the supported model.

The CLI checks a limited metadata and credential-pattern policy. It does not approve execution, recognize every secret, establish provenance or detect arbitrary malicious instructions. The broader repository source gate, distribution checks and advisory audit are separate maintainer tools. Their code, interpreter and reviewed dependencies must be trusted.

Use the fixed maintenance tasks documented in README and CONTRIBUTING with `python -I -S`. They construct fresh environments before starting tools and prevent automatic inheritance of caller API keys, proxy authentication, configuration and agent sockets. This is not an operating-system sandbox: files, keychains, shared accounts and compromised interpreters remain outside the guarantee. Account permissions and branch protection require separate verification; see [credential boundaries](docs/CREDENTIAL_SECURITY.md).

See [the security review](docs/SECURITY_REVIEW.md) for confirmed findings and [the verification report](docs/TEST_REPORT.md) for observed results rather than inferring assurance from the existence of a workflow.
