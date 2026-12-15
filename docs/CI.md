# Reviewing a skill pull request

The repository's own test matrix builds and tests SkillGuard. To review a different repository's skill files, use the composite action in action.yml from a **trusted full commit ID**. Do not run an action, installer or script selected by an untrusted pull request. The 0.2.0 action does not exist in the older v0.1.4 release.

## Offline trial

Keep the verified portable file outside the checkout and run this from a trusted working directory. No account or runner is needed.

```sh
python3 -I -S skillguard.pyz scan ./incoming/skills --strict --format json
```

The action installs the locked PyYAML binary from the package index into temporary storage and runs only the scanner from the pinned action. Its log contains counts and rule IDs. Review details locally. It does not post comments, upload artifacts, or require a write token. Network access is needed for the runner setup and locked dependency installation.

## Example for Linux

Replace the placeholder with the reviewed 40-character commit containing the new action before enabling this workflow. This example is a template, not an active workflow.

```yaml
name: Review skills
on: [pull_request]
permissions:
  contents: read
jobs:
  inspect:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
        with:
          persist-credentials: false
      - uses: moscamara/hermes-agent-skills-toolkit@REPLACE_WITH_REVIEWED_COMMIT
        with:
          path: skills
          profile: generic
          strict: 'true'
```

Keep the action revision and workflow under review. The path must be a single portable workspace-relative location with trusted parents. It cannot be an absolute path, the entire workspace, a symlink, a glob or a parent traversal. Set strict to 'false' only when a warnings-only review is intentional. Errors still fail. Never pass secrets or use a privileged pull_request_target job for this workflow.
