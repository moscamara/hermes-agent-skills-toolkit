# Hermes Agent Skills Toolkit

An independent, early-stage toolkit for reviewing and maintaining reusable AI agent skills. It is not affiliated with Nous Research or OpenAI.

**Status:** v0.1.4 development preview. SkillGuard performs bounded local checks; it is not a security boundary. The [verification report](docs/TEST_REPORT.md) records actual outcomes, and the [security review](docs/SECURITY_REVIEW.md) explains findings and remaining limits. The [publication exposure review](docs/PUBLICATION_EXPOSURE.md) separately covers accessible history and logs. No production certification or external adoption is claimed.

## Why this exists

Agent skills combine natural-language instructions, scripts and metadata. Before enabling an unfamiliar skill, maintainers need a repeatable way to check basic structure, find recognizable credential patterns, and detect file changes. SkillGuard provides that first review step, accompanied by three reusable review workflows.

## Install from a reviewed checkout

Use Python 3.11 or newer, a fresh virtual environment, and a trusted working directory. Python 3.10 is no longer supported; see the [Python support table](https://devguide.python.org/versions/). Start with no existing `dist/` directory. After activating the virtual environment, run:

```sh
python -I -S scripts/tool_environment.py setup
python -I -S scripts/tool_environment.py build
python -I -S scripts/tool_environment.py verify
python -I -S scripts/tool_environment.py install
python -I -S scripts/tool_environment.py bundled-check
```

The fixed-task launcher starts with isolated Python and site initialization disabled (`-I -S`), then constructs a clean environment before starting pip, the verifier or other reviewed tools. It accepts only named maintenance tasks, with no arbitrary command or argument passthrough. No caller variables are copied: home/configuration/cache/temp paths are fresh, Git/pip configuration is disabled or redirected, and proxy credentials, API keys and authentication-agent addresses are not inherited. OS and executable paths are constructed from trusted system locations. See [credential boundaries](docs/CREDENTIAL_SECURITY.md).

The download retrieves wheels matching reviewed SHA-256 locks. Build and installation then use local wheels without an index. The verifier checks archive structure, exact contents, source-byte equality, metadata and wheel `RECORD` hashes before installing the built wheel in a separate temporary environment. It writes `dist/verified-wheel.txt` only after installed-wheel checks pass. Review the checkout and dependency changes before any build: a build backend is executable code. Hashes constrain identity; they do not establish that an upstream package is benign. A conventional `pip install .` does not apply these locks and checks.

This environment policy does not isolate the host filesystem, keychain or network. Use a trusted interpreter and reviewed checkout, preferably on a dedicated account or runner without production key files. Direct commands outside the launcher do not gain its environment policy. Networks that require an authenticated proxy or nonstandard package/Git setup are deliberately unsupported rather than silently inheriting credentials.

## Inspect a skill collection

Keep candidate content separately staged and unchanged during inspection. Run the installed scanner from a trusted directory; do not change into or import from candidate content.

```sh
python -I -m skillguard check path/to/staged-skills --strict
python -I -m skillguard manifest path/to/staged-skills --strict > candidate-baseline.json
python -I -m skillguard verify path/to/staged-skills candidate-baseline.json --strict
```

Create a **new** baseline outside the inspected directory. Confirm that `manifest` exits with code 0 before adopting it, and retain the previous trusted baseline separately. Shell redirection can create an empty file when a command fails. Protect accepted baselines in trusted version control.

| Command | Output and behavior |
|---|---|
| `check` | JSON with inspected skill/file counts and findings. |
| `manifest` | SHA-256 hashes of inspected bytes. Refuses output on errors, an oversized serialized baseline, or warnings in strict mode. |
| `verify` | JSON with added, removed and changed paths, plus findings. Baseline paths are data and are never opened. |

Exit codes are 0 for pass, 1 for rejected findings or changes, and 2 for input/inspection failure. Non-strict manifest warnings remain visible on stderr. **Use `--strict` for a release check.** A clean result does not authorize execution or installation. JSON stdout uses ASCII escapes and LF newlines so its checked byte size is stable across platforms.

## Bundled skills

- `skill-release-review`: evidence-based pre-installation review.
- `evidence-led-research`: source traceability and evidence assessment.
- `change-verification`: acceptance testing and scope review.

The checkout and source distribution contain these folders. The wheel installs the CLI; it does not install skills into an agent. Use the exact filename `SKILL.md` and a containing directory matching the metadata name.

The three files were statically reviewed against the [official Hermes Skills System documentation](https://hermesagent.com/docs/user-guide/features/skills). Live Hermes or Codex discovery and execution have not been tested. Review each skill and consult the official documentation before placing it in an active agent profile.

## Threat model and limits

### Filesystem inspection

The scanner does not execute candidate instructions or scripts, invoke a model, or make network requests. Inspect a **static, separately staged tree with trusted ancestors and minimal privileges**, on every platform. Links, reparse points, multiply linked files, special files and observed filesystem-device crossings are rejected.

On POSIX systems with the required APIs, traversal and reads are anchored to open directory descriptors with no-follow opens and identity checks. Other systems, including Windows, use repeated path/identity checks without claiming equivalent atomic protection. Descriptors and iterators are closed when traversal completes, fails or stops early.

These checks do not create an atomic snapshot. A change in a subtree whose inspection has already finished can escape detection. Concurrent mutation, hostile ancestors, same-device bind mounts and hostile filesystems remain outside the supported model. Use a separately prepared immutable snapshot when stronger consistency is required; SkillGuard is not a sandbox.

### Metadata, paths and credentials

YAML uses a `SafeLoader` subclass with duplicate keys, aliases, excessive complexity and decoded control/format characters rejected. Malformed tags produce generic findings without echoing input. This is a limited metadata policy, not a complete agent-compatibility specification.

Paths must be portable: no traversal components, reserved device names, prohibited Windows characters, trailing dots/spaces, or non-display characters. Case-folded and Unicode-normalized collisions fail inspection. These conservative rules can reject filenames a particular POSIX filesystem accepts. Recognizable token-like paths are redacted.

A small credential-pattern set scans every decodable UTF-8 file regardless of extension. Unknown or encoded secrets, other personal information, malicious prompts and malicious program behavior may be missed. False positives are possible. Review findings privately. The broader repository secret scanner below is a separate maintainer check, not part of the SkillGuard CLI.

### Resource and baseline limits

| Limit | Value and behavior |
|---|---|
| Read per file | 1,000,000 bytes; larger files are rejected. |
| Aggregate file reads | 32,000,000 bytes; exhaustion fails inspection. |
| Directory entries / depth | 2,000 entries / 64 levels below the root. |
| Relative path | 512 characters and portable-path validation. |
| YAML metadata | 16,384 characters, 1,024 nodes, depth 32. |
| Baseline | 4,000,000 bytes; flat structure checked before JSON allocation. |

Unreadable entries and invalid expected-text content are errors. Binary content and excluded directories (`.git`, `.venv`, `__pycache__`, `node_modules`, `.pytest_cache`) are warnings and therefore fail strict mode. Budgets limit work, not a portable wall-clock or exact-memory guarantee.

Baselines must be outside the candidate tree, contain unique portable paths and valid SHA-256 digests, and remain independently trusted. Hashes cover file bytes, not permissions, ownership or ACLs. They identify changes relative to a baseline and do not authenticate provenance.

## Development and verification

CI covers Linux with Python 3.11 through 3.15, plus macOS 15 ARM64 and Windows with Python 3.15. Each job builds and verifies distributions, tests an offline installed wheel outside the checkout, runs regressions and strictly checks the three bundled skills. Platform-specific skips are reported explicitly. The macOS job uses GitHub's standard macos-15 image; tested OS versions are reported rather than inferred from a latest label.

The Ubuntu/Python 3.12 job also audits resolved runtime artifacts and every locked build/audit dependency version. Maintenance tasks use the same clean launcher in CI and local instructions. A separate bounded secret gate scans staged tracked source with credential verification disabled, all 27 pinned detector plugins enabled, and no inline allowlist suppression. It rejects index/worktree differences rather than declaring a different snapshot clean. Its reviewed helper code and interpreter must be trusted; it is not a sandbox for an untrusted repository.

Dependencies have version and artifact-hash locks. Actions use full commit IDs, checkout credentials are not persisted, and the workflow token has read-only repository access. Dependabot proposes updates and weekly CI repeats checks and advisory lookups. A passing advisory query covers known reports at that time only.

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), and [the roadmap](docs/ROADMAP.md). Submit reproducible problems and synthetic cases without real secrets or private agent configurations.
