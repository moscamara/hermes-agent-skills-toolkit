# Local verification: development preview

Environment: Linux, Python 3.13.5, PyYAML 6.0.3.

- `python -m unittest discover -s tests -v`: 15 passed, zero failures or skips.
- `python -m skillguard check skills`: 3 skills, 3 files, zero findings.
- `python -m skillguard manifest skills` with a baseline outside the inspected folder, followed by `verify`: no changes, zero findings.

Not verified: installed CLI on a clean environment, GitHub Actions execution, Windows/macOS, live Hermes loading, independent security review, and external adoption. The report is a local development result, not an external certification.

## v0.1.1 security hardening
Added 14 regression tests (29 total test methods); actual CI results must be verified in the repository's Actions tab. Platform-specific tests can skip when the OS cannot create the relevant file types. Do not claim all tests passed until execution is confirmed.
