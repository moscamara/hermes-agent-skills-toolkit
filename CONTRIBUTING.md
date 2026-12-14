# Contributing

1. Describe the real use case or reproducible failure, including Python and OS versions.
2. Use a branch and keep changes small. Include meaningful regression tests for security and behavior fixes.
3. In a virtual environment, install the checkout and run the checks below.
4. Never commit secrets, personal records, private prompts or unlicensed material. Construct synthetic credentials in tests.
5. Disclose limitations, false-positive risks and dependency changes. Do not suppress an entire scanner rule to hide a single false positive.
6. For proposed skills, state completion criteria, prerequisites and a manual verification example. Candidate content remains data during inspection.

```sh
python -m pip install .
python -m unittest discover -s tests -v
python -m skillguard check skills --strict
python -m pip install -r requirements-build.txt -r requirements-audit.txt
python -m build
python scripts/verify_distribution.py --requirements-output dist/runtime-requirements.txt
python -m pip_audit --strict --progress-spinner off -r dist/runtime-requirements.txt
```

Use a clean `dist/` directory when building; the distribution check requires exactly one wheel and one source archive. The smoke test creates its own temporary virtual environment and exercises only this project's CLI against synthetic skill data.

Maintainers should review diffs, test evidence, compatibility and licensing before merging. Report skipped or unavailable checks honestly. Live agent integration and external adoption must not be claimed without evidence. Security-reporting instructions are in [SECURITY.md](SECURITY.md).
