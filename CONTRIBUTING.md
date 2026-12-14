# Contributing

1. Describe the real use case or reproducible failure, including Python and OS versions.
2. Use a branch and keep changes focused. Add meaningful regression tests for security and behavior fixes.
3. Follow the hash-locked installation procedure in [README.md](README.md), using a fresh virtual environment and empty `dist/` directory.
4. Never commit secrets, personal records, private prompts or unlicensed material. Construct synthetic credentials in tests.
5. Disclose limitations, false positives and dependency changes. Do not disable a detector or add an inline allowlist to hide a finding.
6. For proposed skills, state completion criteria, prerequisites and a manual verification example. Candidate content remains data during inspection.

## Source and artifact checks

After the README's build and installation checks, run from the trusted checkout:

```sh
python -m unittest discover -s tests -v
python -m skillguard check skills --strict
```

The artifact verifier requires exactly one wheel and one source archive in `dist/`. It compares them with current source bytes and rejects unexpected executable extras, links, duplicate/colliding paths, unsupported metadata, changed dependencies and inconsistent hashes. Rebuild after changing any packaged file, including documentation. Its smoke test creates a fresh temporary environment outside the checkout and exercises only this project's CLI against synthetic data.

## Dependency and source-secret checks

Install audit tools from the reviewed universal lock. These commands contact the package index for locked wheels and vulnerability services for advisory data; the source-secret scan does not verify credentials against providers.

```sh
python -I -c "from pathlib import Path; Path('dist/audit-wheels').mkdir(exist_ok=False)"
python -I -m pip download --only-binary=:all: --require-hashes --dest dist/audit-wheels -r requirements-audit.txt
python -I -m pip install --no-index --find-links dist/audit-wheels --only-binary=:all: --require-hashes -r requirements-audit.txt
python -I -m pip_audit --strict --disable-pip --require-hashes --progress-spinner off -r dist/runtime-requirements.txt
python -I scripts/verify_distribution.py --audit-locks requirements-build.txt requirements-audit.txt --audit-output dist/tooling-requirements.txt
python -I -m pip_audit --strict --disable-pip --require-hashes --progress-spinner off -r dist/tooling-requirements.txt
```

Review the diff, then stage the intended release files with `git add` and run:

```sh
python -I scripts/security_checks.py
```

The gate reads the current Git index and copies its regular UTF-8 files into a temporary snapshot through the reviewed bounded reader. Copied bytes must match indexed Git blobs. Unstaged changes, unresolved index entries, missing/linked files, prohibited paths and coverage failures reject the check. CRLF conversion or clean filters that make working-tree bytes differ from indexed bytes are conservatively rejected; use an exact-byte checkout for this publication gate. Git environment overrides cannot select a different index or repository.

The isolated scanner processes files serially with the pinned detect-secrets configuration. It disables credential verification and inline allowlisting, verifies the detector/filter set, and bounds input, output and subprocess lifetime. Findings are summarized without values or filenames. Investigate privately; do not weaken the gate to obtain a green result. It scans the selected tracked snapshot, not untracked files or all repository history.

Run the gate with `python -I` as shown. Helpers load only named reviewed modules; adding the checkout to Python's import path would allow unrelated files to shadow dependencies. Tests and build steps execute reviewed project code and must not be used to assess an arbitrary untrusted repository.

## Updating dependencies

Review changes in `pyproject.toml`, `requirements-build.in` and `requirements-audit.in`, and regenerate their universal SHA-256 locks together. The runtime lock must match project dependencies, the build lock must include the pinned installer, and the audit lock must preserve required detectors. Review transitive packages and hash changes. A version pin alone does not provide artifact integrity.

Run the full matrix after lock changes. Advisory failures, missing wheels, mismatched metadata or vulnerabilities need investigation; do not bypass hash checks, silently build an unreviewed source dependency, or suppress an advisory class.

Report skipped/unavailable checks honestly. Live agent integration, independent review and adoption require separate evidence. Use [SECURITY.md](SECURITY.md) for private vulnerability reporting.
