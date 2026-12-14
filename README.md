# Hermes Agent Skills Toolkit

An independent, early-stage toolkit for reviewing and maintaining reusable AI agent skills. It is not affiliated with Nous Research or OpenAI.

**Status:** v0.1.1 security hardening preview. No external adoption, production security certification, or official Hermes integration is claimed.

## Why this exists
Agent skills combine natural-language instructions, scripts and metadata. Before enabling an unfamiliar skill, maintainers need a reproducible way to check basic structure, find obvious credential patterns, and detect unexpected file changes. SkillGuard provides a local review gate, accompanied by reusable review workflows.

## Quick start
Python 3.10+ is required. Create a virtual environment and activate it for your OS, then:

```sh
python -m pip install .
python -m skillguard check skills
python -m unittest discover -s tests -v
```

Inspect a third-party bundle without running its scripts:

```sh
skillguard check path/to/staged-skills
skillguard manifest path/to/staged-skills > baseline.json
skillguard verify path/to/staged-skills baseline.json
```

Store the baseline **outside the inspected directory**, preferably in trusted version control. `check` emits JSON. `manifest` emits SHA-256 hashes for successfully inspected files, and refuses to generate a baseline if errors were detected. `verify` compares added, removed and changed paths against the baseline. Exit codes: 0 = pass, 1 = findings classified as errors or file changes, 2 = input/inspection failure. Warnings do not fail a check by default. Add `--strict` to `check`, `manifest`, or `verify` to fail on warnings as well. Strict mode is recommended for release gates.

## Bundled skills
- `skill-release-review`: evidence-based pre-installation review.
- `evidence-led-research`: source traceability and evidence assessment.
- `change-verification`: acceptance testing and scope review.

Review the contents yourself before copying an individual skill folder to the user-local Hermes skill directory. For installation details and supported metadata, consult the [official Hermes documentation](https://hermes-agent.nousresearch.com/docs/user-guide/skills/bundled/software-development/software-development-hermes-agent-skill-authoring). Restart or start a new session if your agent caches skill discovery. The toolkit does not install anything into Hermes automatically.

## Threat model and limits
- Runs locally; never invokes candidate code or follows links under ordinary static-directory inspection. Do not scan a directory being actively modified by an untrusted process; this is not a sandbox.
- Uses safe YAML parsing with duplicate keys and aliases rejected; applies a limited metadata policy, not a full compatibility specification.
- Looks for a few recognizable credential patterns in all decodable UTF-8 files regardless of extension; it is not a comprehensive secret detector, malware analyzer, prompt-injection detector or code security audit.
- Files larger than 1 MB, unreadable files, links, special files and invalid expected-text content generate errors. Binary files and excluded dependency/VCS directories produce warnings; review separately. Inspection stops with an error above 2,000 entries or 32 MB total reads. Baselines are limited to 4 MB, must be outside the scanned tree, and cannot contain duplicate or unsafe paths.
- Hash manifests show changes relative to a trusted baseline, not authenticity or authorship. A maliciously modified baseline defeats this comparison.
- A clean report is only a first review step. Read all instructions and scripts, verify provenance and permissions, and use isolation before running unfamiliar code.

## Contributing
See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) [the roadmap](docs/ROADMAP.md) and [security review](docs/SECURITY_REVIEW.md). Submit reproducible problems, sanitized test cases and small reviewable changes. Do not post real secrets or private agent configurations.
