# Changelog

## 0.1.1 (security hardening preview)
- Bound directory entries, total file reads, YAML depth and node count, and baseline size.
- Reject known links, hard links, special files, unsafe paths and malformed or duplicate baseline keys.
- Scan UTF-8 files independent of extension, redact unsafe paths, and add strict warning handling.
- Pin CI actions, disable persisted checkout credentials, add OS matrix and Dependabot configuration.
- Add regression tests. See the security review for remaining limitations.

## 0.1.0 (development preview)
- Added read-only skill metadata validation and basic secret-pattern checks.
- Added deterministic SHA-256 manifest creation and comparison.
- Added three original review workflows, local tests, and a proposed GitHub Actions workflow.
