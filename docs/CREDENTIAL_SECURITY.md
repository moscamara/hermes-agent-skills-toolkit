# Credential boundaries and account controls — v0.1.4

Review date: 2026-12-15 (Australia/Adelaide). Starting repository snapshot: 5f4273ad3d37a66452525c2b29b8bd187a9e5892.

## What this change protects

The project does not require a user's model-provider API keys. Its public inspection commands do not call a model/API, automatically load dotenv configuration or execute candidate skill content. A file explicitly included in the inspected tree remains input data; recognizable secrets are reported without reproducing their values.

Earlier maintainer helpers copied most environment variables into child processes. Although they did not intentionally use application keys, exported keys and proxy credentials could reach build, installer or audit processes. Version 0.1.4 constructs a new environment rather than attempting to guess every sensitive variable name.

The documented entry point is:

```sh
python -I -S scripts/tool_environment.py TASK
```

The outer launcher uses only the standard library, with isolated Python startup and site initialization disabled before task dispatch. Its fixed tasks cover setup, build, verify, install, tests, bundled-check, audit-setup, audit, source-check and windows-probe. It accepts no arbitrary executable, module, shell command or extra arguments. Reviewed children use isolated Python with the installed, hash-locked dependencies available.

| Boundary | Implemented behavior |
|---|---|
| Environment | No caller variables are inherited, including unknown key names, proxy authentication, SSH-agent addresses, cloud credentials or Python/pip overrides. |
| Home and configuration | Fresh home, XDG directories, Windows app-data paths, cache and netrc file; pip and Git system/global configuration are disabled or redirected. |
| Temporary storage | Source snapshots, smoke work directories and child state ignore caller TMP/TEMP/TMPDIR and tempfile's cached default. POSIX uses the explicit system /tmp parent; Windows uses the current process token's native profile directory as the parent of fresh random private work directories. |
| Executable selection | A constructed PATH and absolute Python executable; Git is selected from fixed system locations. Windows directories come from native OS folder queries. |
| Bootstrap | Venv and ensurepip run as clean child processes instead of inheriting the parent environment in an in-process bootstrap. |
| Process results | Bounded output and deadlines; generic command/argument/I/O failure messages; validated test and audit summaries rather than raw child diagnostics. |

Both maintainer helpers also apply the environment policy to their own child processes. Running a helper directly does not retroactively clean the environment of its already-started Python process. Use the launcher for the earlier startup boundary.

Windows profile discovery uses [GetUserProfileDirectoryW](https://learn.microsoft.com/en-us/windows/win32/api/userenv/nf-userenv-getuserprofiledirectoryw) with an explicit TOKEN_QUERY handle from [OpenProcessToken](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-openprocesstoken), System32-only DLL loading, bounded allocation, local-path validation and handle cleanup. Shell lookup remains limited to system Program Files locations. The native Windows gate checks dependency availability, temporary-base discovery, private-directory creation and nested bounded processes, emitting only fixed Boolean phases. It detected and localized a fail-closed compatibility problem with the earlier user-folder lookup under a clean environment; caller profile or credential variables were not restored to work around that failure.

## What it does not protect

This is credential-inheritance reduction, not an OS sandbox. It does not revoke process access to host files, the keychain, network, kernel, shared user sessions or other applications. The interpreter, standard library, OS/system directories, reviewed checkout and dependencies remain trusted. A compromised interpreter or process running with the user's file permissions may still access credentials stored elsewhere on the host.

Use a dedicated non-administrator account or appropriately isolated runner without live production key files when stronger separation is needed. Do not mount the user's Hermes configuration, SSH directory or cloud credential stores into an untrusted execution environment. Build/test code is executable; the launcher is not permission to run an unreviewed fork or pull request.

The policy deliberately does not import authenticated proxies, custom indexes, user Git configuration or nonstandard Git installations. Such environments fail instead of silently reintroducing credential inheritance. Do not weaken the allowlist to make an unrelated corporate network configuration work without a separate review.

Hash locks establish identity relative to reviewed artifacts; they do not prove upstream software benign. The scanner cannot recognize every secret encoding, personal record, malicious instruction or unknown vulnerability. A clean result does not establish that a key was never exposed elsewhere.

## Publication evidence

The [publication exposure audit](PUBLICATION_EXPOSURE.md) extends beyond current source: it covers accessible Actions logs, PR/comment text and history reachable from listed refs, PR identifiers and Actions heads. It found no unresolved credential exposure in that captured scope. It does not cover deleted/unlisted objects, expired logs, external linked content or values masked by GitHub.

Native CI and exact test counts for the submitted version are recorded in [TEST_REPORT.md](TEST_REPORT.md). Earlier version results are identified as historical rather than reused as proof for new code.

## Account settings: observed status and remaining work

Account settings are external state. No source file, test or documentation claim can enforce a GitHub branch rule or secure the user's devices.

| Control | Observed status on 2026-12-15 |
|---|---|
| Repository visibility | Private. No visibility change was made. |
| Codex Connector repository selection | The installation reports selected-repository access; its accessible-repository list contains this repository only. |
| ChatGPT plugin permission | The connection inherits the user's existing low-risk-action review setting. Empty recorded OAuth scopes do not establish that the integration has no permissions. |
| Workflow source permissions | contents: read; no application secrets context; no privileged pull-request target trigger; checkout credentials are not persisted. |
| Main branch protection | GitHub returned protected: false and status-check enforcement off. |
| Ruleset eligibility | GitHub returned HTTP 403 stating that this private repository requires a qualifying plan or public visibility for that feature. No plan or visibility change was made. |
| Account 2FA/passkeys, sessions and administrator-only settings | Not verified or changed. The connected browser was unavailable; the fallback browser reached GitHub's sign-in page. |
| Real API keys and provider settings | No real key values were retrieved, rotated or tested. Provider usage limits, key permissions and revocation state remain outside this repository review. |

### Concrete configuration to apply when administration is available

For the default branch, use an active branch ruleset with no routine bypass actor. Block branch deletion and non-fast-forward updates. Require pull requests, resolved review conversations and the current branch to be up to date with all seven checks below successful. GitHub's check-run API for the reviewed head reports GitHub Actions as integration ID 15368 for every listed context:

```text
test (ubuntu-latest, 3.11)
test (ubuntu-latest, 3.12)
test (ubuntu-latest, 3.13)
test (ubuntu-latest, 3.14)
test (ubuntu-latest, 3.15)
test (macos-15, 3.15)
test (windows-latest, 3.15)
```

Bind required checks to that observed GitHub Actions integration. Add one independent approving review only when a real second trusted reviewer is available; do not lock a sole maintainer out or describe self-review as independent review. Requirements without an enforced ruleset are recommendations, not an active technical barrier.

At repository Actions settings, keep the default workflow token read-only, disable workflows creating/approving pull requests, and require approval for all external fork contributors. Do not approve execution of unreviewed changes to workflow, build, installer or test files merely because the existing branch is clean.

At account settings, verify 2FA and a phishing-resistant passkey/security key, recovery access and current sessions. Retain only required app/repository access. These steps must use the legitimate signed-in account and any required credential enrollment must be completed by its owner. A source review cannot infer their current state.

At each API provider, use project-specific least-privilege keys and review usage/cost controls. If there is actual exposure or suspicious usage, revoke/rotate the affected key and update legitimate consumers. Removing a committed file alone does not invalidate an exposed credential. Never put real keys into a reproduction, issue, chat or test.

Primary operational references: [branch protection](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches), [secure Actions use](https://docs.github.com/en/actions/reference/security/secure-use), [GitHub App access](https://docs.github.com/en/apps/using-github-apps/reviewing-and-modifying-installed-github-apps), [account protection](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/preventing-unauthorized-access), and [API key safety](https://help.openai.com/en/articles/5112595-best-practices-for-api-key-safety).
