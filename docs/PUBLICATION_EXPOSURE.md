# GitHub publication exposure review

Review date: **2026-12-15, Australia/Adelaide**. Captures ran from 00:14 to 00:27:30 ACDT (2026-12-14 13:44–13:57:30 UTC).

Repository: [moscamara/hermes-agent-skills-toolkit](https://github.com/moscamara/hermes-agent-skills-toolkit). Audited head: [5f4273ad3d37a66452525c2b29b8bd187a9e5892](https://github.com/moscamara/hermes-agent-skills-toolkit/commit/5f4273ad3d37a66452525c2b29b8bd187a9e5892).

**No actual credential was identified in the accessible material scanned.** The scanner reported 967 high-entropy hexadecimal occurrences; individual review accounted for every occurrence as a Git object identifier, leaving **zero unresolved findings**. This is a scoped detection result, not proof that no credential has ever been exposed.

This was a maintainer-assisted, AI-assisted, read-only exposure review. It did not retrieve real API keys, verify credentials with providers, execute candidate skills, delete remote material or change repository visibility. It supplements the earlier source/history review in [SECURITY_REVIEW.md](SECURITY_REVIEW.md).

## Captured coverage

| Surface | Observed coverage |
|---|---|
| Actions | 18 runs, 18 attempts, 77 jobs and 76 available job logs. |
| Actions artifacts | Zero listed artifacts; no artifact download was required. |
| Releases and assets | Zero releases and no listed release assets. |
| Issues and pull requests | 2 pull requests, zero standalone issues and 2 conversation comments. |
| Reviews | Zero submitted reviews and zero inline review comments. |
| Commit comments | All 15 per-commit collections inspected; zero comments. |
| Refs | 1 branch, 2 PR refs and zero tag refs. |
| Historical source | 15 commits, 13 complete recursive trees and 98 unique file blobs totaling 680,370 bytes. |

History traversal started from current refs, PR head/base/merge identifiers and every listed Actions head commit. Every referenced parent was accounted for. The exact decoded bytes of all 98 blobs matched their declared size and Git blob identifier. No submodule entry or truncated recursive tree was present.

Collections were requested with pagination. Every result fit within its requested page; Actions run and attempt-job counts matched their reported totals. The unsupported tag-list route was covered by the complete refs inventory. The unsupported repository-wide commit-comment route was covered by all 15 individual commit-comment collections. No GitHub attachment reference was found in the captured PR/comment material.

The one unavailable log belongs to **job 151664717921** in [run 49292913968](https://github.com/moscamara/hermes-agent-skills-toolkit/actions/runs/49292913968). That job was cancelled before execution, had zero steps and had no downloadable log. It is not counted as a scanned log.

## Scan and finding review

The corpus comprised **299 inputs totaling 6,129,502 bytes**: 247 exact connector text captures and 52 additional decoded metadata views. The decoded views expose the actual strings in messages, comments and other metadata instead of relying only on their JSON-escaped representation.

The pinned detect-secrets 1.5.0 configuration used all 27 detectors, serial scanning and bounded child-process output. Credential verification and inline allowlist suppression were disabled. Lock-file, non-text-file and Swagger filename exclusions were also disabled; the project's configured content heuristics remained active.

The raw result was **967 Hex High Entropy String occurrences in 63 inputs**. Each was checked at its reported location against the hashed finding and provenance from retrieved commit/tree metadata or verified source blobs. All 967 occurrences corresponded to **171 distinct Git object identifiers**. No credential-specific detector finding remained, and **zero findings were unresolved**. No global allowlist, baseline entry or detector suppression was added to dismiss the findings. Matched values and raw captures are intentionally omitted from this public report.

The closing inventory check found the same main head, no additional publication surfaces and unchanged captured string content. Only four numeric repository-size fields changed. This report describes that snapshot; later commits, CI runs and publication changes require an incremental check.

## Limits

- Coverage is restricted to accessible API material and history reachable from the enumerated refs, PR identifiers and workflow heads. It does not establish absence from deleted or unlisted refs, unavailable dangling objects, expired logs or deleted artifacts.
- GitHub-masked values cannot be recovered or assessed from the captured logs. No attempt was made to retrieve credentials or test whether any candidate value authenticates.
- External linked content was not fetched as part of this corpus. The empty artifact/release inventory establishes that no listed binary asset required inspection at capture time; it is not a claim about previously deleted assets.
- Pattern and entropy detectors can miss unknown, split, encoded or otherwise unrecognized credentials. The scan does not prove the absence of personal information, malicious prompts or malicious code.
- This review is not an independent human audit, penetration test, certification, account-permission review or evidence of live Hermes/Codex integration. Repository visibility and approval to publish remain separate decisions.

The underlying private evidence inventory records source locations, object identifiers, capture sizes, content hashes, pagination outcomes and individual finding classifications. Raw logs, captures and match details are not included in the repository.
