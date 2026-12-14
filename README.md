# Hermes Agent Skills Toolkit

An independent, early-stage toolkit for reviewing and maintaining reusable AI agent skills. It is not affiliated with Nous Research or OpenAI.

**Status:** v0.1.2 development preview. SkillGuard performs bounded local checks; it is not a security boundary. See the [verification report](docs/TEST_REPORT.md) and [security review](docs/SECURITY_REVIEW.md) for actual evidence and limits. No production certification or external adoption is claimed.

## Why this exists

Agent skills combine natural-language instructions, scripts and metadata. Before enabling an unfamiliar skill, maintainers need a repeatable way to check basic structure, find recognizable credential patterns, and detect file changes. SkillGuard provides that first review step, accompanied by three reusable review workflows.

## Quick start

From a checkout of this repository, use Python 3.10 or newer. Create and activate a virtual environment for your OS, then run:

```sh
python -m pip install .
python -m skillguard check skills --strict
python -m unittest discover -s tests -v
```

Inspect a separately staged third-party collection, or a single skill directory, without running its contents:

```sh
skillguard check path/to/staged-skills --strict
skillguard manifest path/to/staged-skills --strict > candidate-baseline.json
skillguard verify path/to/staged-skills candidate-baseline.json --strict
```

Create a **new** baseline file outside the inspected directory. Confirm that `manifest` exits with code 0 before adopting the output, and retain the trusted previous baseline separately. Shell redirection can create an empty file when a command fails. Keep accepted baselines in trusted version control.

| Command | Output and behavior |
|---|---|
| `check` | JSON with inspected skill/file counts and findings. |
| `manifest` | SHA-256 hashes of inspected file bytes. Refuses output on errors; emits any allowed warnings on stderr. |
| `verify` | JSON with added, removed and changed paths, plus current findings. Paths in the baseline are data and are never opened. |

Exit codes are 0 for pass, 1 for rejected findings or detected changes, and 2 for input/inspection failure. Warnings are visible but do not fail the default mode. `--strict` rejects warnings as well; use it for a release check. A clean result does not authorize execution or installation.

## Bundled skills

- `skill-release-review`: evidence-based pre-installation review.
- `evidence-led-research`: source traceability and evidence assessment.
- `change-verification`: acceptance testing and scope review.

The source checkout and source distribution contain these folders. The Python wheel installs the SkillGuard CLI; it does not install skills into an agent.

The three files have been statically reviewed against the [official Hermes Skills System documentation](https://hermesagent.com/docs/user-guide/features/skills). Live Hermes or Codex discovery and execution have not been tested. Review each skill before placing its folder in the active Hermes profile's skills directory; the default location is `~/.hermes/skills/<skill-name>/SKILL.md`. Consult the official documentation for the current installation and discovery behavior.

## Threat model and limits

- The scanner runs locally and does not execute candidate instructions or scripts, invoke a model, or make network requests. Installing the Python package may download its declared dependencies.
- Inspect a static, separately staged tree with trusted ancestors and minimal privileges. Child symlinks, reparse points, hard links and special files are rejected. Concurrent changes to ancestor directories, bind mounts and hostile filesystems are outside the supported model; SkillGuard is not a sandbox.
- YAML parsing uses a `SafeLoader` subclass with duplicate keys, aliases and excessive complexity rejected. Malformed tagged values produce generic findings without exposing parser input. This is a limited metadata policy, not a full agent-compatibility specification.
- A small set of credential patterns is checked in all decodable UTF-8 files, regardless of extension. Known token-like paths and unsafe control/format characters are redacted. Unknown or encoded credentials, other private information, malicious prompts and malicious program behavior may be missed. False positives remain possible; review findings without publishing suspected secret values.
- Files above 1,000,000 bytes, unreadable entries and invalid expected-text content generate errors. Binary content and excluded directories (`.git`, `.venv`, `__pycache__`, `node_modules`, `.pytest_cache`) produce warnings. The entry budget is 2,000; the aggregate read budget is 32,000,000 bytes. Budget exhaustion fails the inspection.
- Baselines are limited to 4,000,000 bytes, must be outside the scanned tree and must contain unique, safe relative paths and valid SHA-256 digests. Hashes cover content, not file modes, ownership or ACLs. They show changes relative to the baseline, not authenticity; an untrusted baseline defeats that comparison.
- Read all instructions and scripts, verify provenance and intended permissions, and use suitable isolation before enabling unfamiliar skills.

## Development and verification

CI runs unit tests and strict bundled-skill checks on Linux with Python 3.10, 3.12 and 3.13, and on macOS and Windows with Python 3.13. It builds a source distribution and wheel, then tests the installed wheel from a clean virtual environment outside the checkout. A strict dependency audit uses the dependencies actually resolved during that installation.

Runtime and build versions are pinned. Dependabot checks for updates weekly, and a scheduled CI run repeats the checks and advisory lookup. This does not guarantee that a dependency has no undiscovered vulnerabilities.

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), [the roadmap](docs/ROADMAP.md) and [the security review](docs/SECURITY_REVIEW.md). Submit reproducible problems and synthetic test cases. Do not include real secrets or private agent configurations.
