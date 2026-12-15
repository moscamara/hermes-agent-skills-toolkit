# SkillGuard

Review agent skills before you enable them. Check a folder or a ZIP, locate script capabilities worth a closer look, and compare updates against file hashes you trust.

**0.2.0 · development preview.** Python 3.11+ is required. No Hermes installation, agent account, model, API key or network is needed to scan. SkillGuard never imports the candidate, runs its commands or installs it. It cannot prove safety. This project is independent of the agent vendors.

[คู่มือภาษาไทย](docs/START_TH.md) · [Profiles and coverage](docs/PROFILES.md) · [GitHub Actions](docs/CI.md) · [Test evidence](docs/TEST_REPORT.md)

## Try it

[Download v0.2.0](https://github.com/moscamara/hermes-agent-skills-toolkit/releases/tag/v0.2.0) and choose **SkillGuard-Mac-v0.2.0.zip** for the macOS menu or **skillguard.pyz** for the command line. Compare the SHA-256 hash of your file with its entry in **SHA256SUMS.txt** before running it. On macOS, run `shasum -a 256 SkillGuard-Mac-v0.2.0.zip` in the download folder.

Use the portable **skillguard.pyz** from a trusted build. Verify the checksum through a trusted channel before running it. Run from a trusted directory outside the candidate. Do not run an executable that came inside an unfamiliar skill.

```sh
python3 -I -S skillguard.pyz scan ./skills
python3 -I -S skillguard.pyz scan incoming.zip --profile codex --format html --output review.html
python3 -I -S skillguard.pyz scan --installed
```

**macOS quick start.** Extract the verified SkillGuard-Mac ZIP into a trusted writable location. Open **SkillGuard.command** to use the Thai menu. Try option 1 with **examples/demo.zip**, then **examples/demo-update.zip**. The first passes and the second requests a tool, which produces a warning. Both samples are inert text. The menu saves new private reports beside the launcher. See the [walkthrough](docs/START_TH.md). The local kit is unsigned and requires a trusted installation of Python 3.11 or newer.

The portable file contains Python sources for SkillGuard and its locked PyYAML dependency, plus both licenses. It runs with isolated startup and site initialization disabled. On macOS, the Thai **SkillGuard.command** menu also accepts Finder drops. Keep the launcher, menu.py and skillguard.pyz together in a trusted writable folder.

A scan can return **REVIEW** for a legitimate video-editing skill that starts FFmpeg. Inspect the indicated file and line before deciding whether its arguments and permissions fit your task. Warnings identify capabilities or gaps in coverage. They do not establish that anything ran.

| Result | Meaning | Exit |
| --- | --- | --- |
| PASS | No findings under the selected checks. | 0 |
| REVIEW | Warnings only. Inspect before enabling. | 0, or 1 with `--strict` |
| BLOCKED | Errors, protected files, unsafe inputs or incomplete inspection. | 1 |
| CHANGED | Baseline file list or content differs. An error takes priority. | 1 |
| Input or output failure | Invalid arguments, unreadable root, invalid baseline, or report could not be saved. | 2 |

Use `--format json` for automation and `--format html --output review.html` for an offline, expandable report. A compact terminal summary groups repeated findings. JSON and HTML include every recorded finding. Multi-skill scans add a `by_skill` JSON summary, grouped by the nearest containing skill folder and sorted by errors and warnings. The HTML and terminal summaries highlight folders with errors. Always review shared and unassigned findings as well. Pattern rules report their first matching line per file. HTML contains no scripts, remote assets or telemetry. Paths are relative but can still be private.

## Compare a reviewed update

Once you have read and accepted the original files, store their hashes separately. Use new output names in a trusted folder. SkillGuard refuses existing destinations and destinations inside the inspected directory.

```sh
python3 -I -S skillguard.pyz baseline create ./reviewed-skills ./trusted.json
python3 -I -S skillguard.pyz baseline verify ./updated-skills ./trusted.json
python3 -I -S skillguard.pyz baseline verify ./updated-skills ./trusted.json --format html --output changes.html
```

The baseline records relative paths and SHA-256 hashes, not approvals, signatures, ownership or permissions. Compare the same layout on both sides. ZIP comparisons use member names and uncompressed bytes, so changing the top-level directory changes the path list. Keep your previous baseline until you have reviewed differences. The new baseline workflow refuses excluded directories even without strict mode. Legacy manifest and verify behavior is preserved.

## Profiles

The default for an explicit path is **generic**. Select `--profile codex`, `claude`, `hermes`, `openclaw` or `cursor` for a focused metadata policy. Only the Hermes profile applies the legacy suggestion to keep descriptions within 60 characters. These are selected static checks. They do not launch or certify any host.

`scan --installed` checks conventional user skill directories by location. It never reads host settings to discover more. Keep installations unchanged throughout the scan. Linked entries, private stores and coverage gaps are reported. The [profile table](docs/PROFILES.md) describes precisely which locations are checked and what is omitted.

## Portable build and existing package name

The Python distribution retains the name `hermes-skillguard-toolkit` for compatibility. The entry point is `skillguard`. The source distribution includes the example skills, tests, local launcher and maintainer tooling. The wheel installs only the scanner. To build a portable copy, use the following procedure and run `python -I -S scripts/tool_environment.py portable` in the same environment after verification. It creates `dist/skillguard.pyz` and a versioned `dist/SkillGuard-Mac-v*.zip` containing the same application, a local launcher, documentation, checksums and two small example archives. Build in a clean output directory. The portable task refuses existing outputs.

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

The install task requires a virtual environment and replaces the SkillGuard package even for same-version rebuilds. It does not reinstall unrelated packages. The download retrieves wheels matching reviewed SHA-256 locks. Build and installation then use local wheels without an index. The verifier checks archive structure, exact contents, source-byte equality, metadata and wheel `RECORD` hashes before installing the built wheel in a separate temporary environment. It writes `dist/verified-wheel.txt` only after installed-wheel checks pass. Review the checkout and dependency changes before any build: a build backend is executable code. Hashes constrain identity; they do not establish that an upstream package is benign. A conventional `pip install .` does not apply these locks and checks.

This environment policy does not isolate the host filesystem, keychain or network. Use a trusted interpreter and reviewed checkout, preferably on a dedicated account or runner without production key files. Direct commands outside the launcher do not gain its environment policy. Networks that require an authenticated proxy or nonstandard package/Git setup are deliberately unsupported rather than silently inheriting credentials.

## JSON interface for existing integrations

The installed console command accepts the same scan and baseline commands as the portable file. The original JSON commands remain available. Keep candidate content separately staged and unchanged during inspection. Run the installed scanner from a trusted directory; do not change into or import from candidate content.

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

### Archive inspection

ZIP and ZIP-based .skill inputs are inspected in memory without extracting files. The reader checks central and local records, actual counts, offsets, contiguous data, directory conflicts, portable paths, member types, expansion limits and checksums of inspected members. It supports stored and deflated entries with common timestamp and Unix extra fields. Encrypted, split, ZIP64, self-extracting and unknown formats fail closed. Neither archive comments nor extra-field payloads are scanned for secrets. Nested archives are hashed and flagged for separate review. Skipped entries and protected paths are never treated as approved.

### Metadata, paths and credentials

YAML uses a `SafeLoader` subclass with duplicate keys, aliases, excessive complexity and decoded control/format characters rejected. Malformed tags produce generic findings without echoing input. This is a limited metadata policy, not a complete agent-compatibility specification.

Paths must be portable: no traversal components, reserved device names, prohibited Windows characters, trailing dots/spaces, or non-display characters. Case-folded and Unicode-normalized collisions fail inspection. These conservative rules can reject filenames a particular POSIX filesystem accepts. Recognizable token-like paths are redacted.

Common local credential stores are rejected by name without opening or hashing individual files. For ZIP inputs the outer archive is read as bytes, but protected file entries are not decoded or hashed. A small credential-pattern set scans remaining decodable UTF-8 files regardless of extension. Unknown or encoded secrets, other personal information, malicious prompts and malicious program behavior may be missed. False positives are possible. Review findings privately. The broader repository secret scanner below is a separate maintainer check, not part of the SkillGuard CLI.

Script review uses local indicators of network calls, environment access, process launches, dynamic execution, file deletion, permission changes, sensitive paths and downloads piped to an interpreter. It also surfaces skill hooks, requested tool access, selected Codex MCP declarations, inline command forms, directional formatting controls and a few common English and Thai phrases asking to override earlier instructions. Matching lines can be comments, examples or unreachable code. Split, computed, encoded and indirect behavior can be missed. See [scope and limitations](docs/PROFILES.md).

### Resource and baseline limits

| Limit | Value and behavior |
|---|---|
| Read per file | 1,000,000 bytes; larger files are rejected. |
| Aggregate file reads | 32,000,000 bytes; exhaustion fails inspection. |
| Directory entries / depth | 2,000 entries / 64 levels below the root. |
| Relative path | 512 characters and portable-path validation. |
| YAML metadata | 16,384 characters, 1,024 nodes, depth 32. |
| ZIP input | 34,000,000 bytes, up to 2,000 paths including implied folders and 32,000,000 expanded bytes. |
| Installed discovery | Up to 10,000 entries per pass and 64,000,000 read bytes per known root, same per-file and depth limits. |
| Baseline | 4,000,000 bytes; flat structure checked before JSON allocation. |

Unreadable entries and invalid expected-text content are errors. Binary content and excluded directories (`.git`, `.venv`, `__pycache__`, `node_modules`, `.pytest_cache`) are warnings and therefore fail strict mode. Budgets limit work, not a portable wall-clock or exact-memory guarantee.

Baselines must be outside the candidate tree, contain unique portable paths and valid SHA-256 digests, and remain independently trusted. Hashes cover file bytes, not permissions, ownership or ACLs. They identify changes relative to a baseline and do not authenticate provenance.

## Development and verification

The CI workflow targets Linux with Python 3.11 through 3.15, plus macOS 15 ARM64 and Windows with Python 3.15. Each job builds and verifies distributions, tests an offline installed wheel outside the checkout, runs regressions and strictly checks the three bundled skills. Platform-specific skips are reported explicitly. The macOS job uses GitHub's standard macos-15 image; tested OS versions are reported rather than inferred from a latest label.

The Ubuntu/Python 3.12 job also audits resolved runtime artifacts and every locked build/audit dependency version. Maintenance tasks use the same clean launcher in CI and local instructions. A separate bounded secret gate scans staged tracked source with credential verification disabled, all 27 pinned detector plugins enabled, and no inline allowlist suppression. It rejects index/worktree differences rather than declaring a different snapshot clean. Its reviewed helper code and interpreter must be trusted; it is not a sandbox for an untrusted repository.

Dependencies have version and artifact-hash locks. Actions use full commit IDs, checkout credentials are not persisted, and the workflow token has read-only repository access. Dependabot proposes updates and weekly CI repeats checks and advisory lookups. A passing advisory query covers known reports at that time only.

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), and [the roadmap](docs/ROADMAP.md). Submit reproducible problems and synthetic cases without real secrets or private agent configurations.
