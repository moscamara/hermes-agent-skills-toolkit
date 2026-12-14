# Pre-publication security review — 2026-12-14

Scope: source and workflow at `af0de4d8079521c768ae7075303927be6a8ff064`, followed by a hardening patch. This is a maintainer-assisted source review, not an independent penetration test, security certification, or Codex Security Cloud scan.

| ID | Risk | Remediation and verification |
|---|---|---|
| SG-01 | Medium: unbounded aggregate directory entries, file bytes and metadata complexity may exhaust resources | Entry/byte budgets, bounded YAML depth/nodes; regression tests. |
| SG-02 | Medium: secret-like file and directory names may be echoed; extension-based scanning misses obvious text secrets | Reject unsafe paths without echoing them; inspect UTF-8 regardless of suffix; regression tests. |
| SG-03 | Medium: baseline parser accepted duplicate JSON keys, unsafe paths, boolean format, and unbounded input | Strict bounded manifest parser, separate baseline location; regression tests. |
| SG-04 | Medium: hard links and special files can expose unrelated bytes or block reads | Reject known unsafe file types and multiple links; check descriptor identity and metadata; regression tests. |
| SG-05 | Medium: mutable GitHub Action version refs and persisted checkout credentials increase supply-chain exposure | Pin verified release commits; disable credential persistence; read-only token; add Dependabot and timeout. |
| SG-06 | Low: warnings and exclusions could be overlooked | Strict mode fails on warnings, including excluded directories or unscanned binary data. |

## Limits and release gate
- Not a sandbox. Only inspect a static, separately staged directory, with minimal privileges. A concurrently modified ancestor directory, bind mount or hostile filesystem is not a supported threat model. Hard-link rejection is intentionally conservative.
- Pattern matching does not guarantee absence of secrets, malicious prompts or executable code. Encoded, obfuscated and unknown credential formats may be missed. Paths may still contain other private information; never publish unreviewed logs.
- A manifest proves changes relative to a trusted baseline, not origin. Never trust a baseline delivered with an untrusted bundle.
- Before public release: review full repository history and rights to publish, check dependency advisories against the actual resolved dependencies, confirm CI passes on each platform, test actual Hermes/Codex skill loading, and obtain independent review if used as a security gate. Private vulnerability reporting should be enabled in repository settings.
- No external users or adoption are claimed. Repository visibility remains private until the maintainer explicitly decides to publish.
