# Contributing

1. Describe the real use case or reproducible failure, including Python and OS versions.
2. Use a branch and keep changes small. Include tests for new rules and regressions.
3. Run `python -m unittest discover -s tests -v` and `python -m skillguard check skills`.
4. Never commit secrets, personal records, private prompts or unlicensed material. Use synthetic fixtures.
5. Clearly disclose limitations, false-positive risks and significant dependency changes.
6. For proposed skills, include explicit completion criteria, prerequisites and a manual verification example.

Maintainers should review diffs, test evidence, compatibility and licensing before merging. Do not fabricate contribution activity or adoption metrics.
