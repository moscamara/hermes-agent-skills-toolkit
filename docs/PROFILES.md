# Profile and coverage guide

A profile selects static checks. It cannot attest that a particular agent version will discover or run a skill. SkillGuard does not contact these services.

| Profile | Checks in addition to common path, size and content checks |
| --- | --- |
| `generic` | A conservative subset of [Agent Skills](https://agentskills.io/specification). Require a lowercase ASCII name with digits and single internal hyphens, 1–64 characters, matching its containing folder. Require 1–1,024 characters of description and a nonempty body. Validate compatibility length and metadata mapping when present. |
| `codex` | Also flag unfinished description placeholders and angle brackets. Check selected fields in optional agents/openai.yaml, including interface strings, relative icon paths, declarations of MCP tool dependencies and the implicit-invocation Boolean. These checks were derived from the local skill-creator reference and quick validator. They do not check every host rule or load referenced assets. |
| `claude` | Follow [Claude Code](https://code.claude.com/docs/en/skills) for omitted metadata, optional names, descriptions, invocation switches, shell and hook shape. Allow a body without frontmatter. Flag the reserved synced folder. Long descriptions may be truncated. SkillGuard retains conservative name and YAML rules. |
| `hermes` | Keep the earlier local 60-character description suggestion as a warning. This is a project preference, not an assertion of a hard [Hermes](https://hermesagent.com/docs/user-guide/features/skills) limit. |
| `openclaw` | Allow the folder name as a fallback and allow explicit names to differ. Check invocation flags and the tool name for direct dispatch. Require valid YAML, without the [OpenClaw](https://docs.openclaw.ai/tools/skills) parser fallback. |
| `cursor` | Apply the common checks and validate the disable-model-invocation flag for the [Cursor-style layout](https://docs.grok.com/build/agents-window/skills). |

For a flat ZIP with SKILL.md at its root there is no folder name to compare with the declared name. Supply a named enclosing directory when relying on folder checks. Any required name is still validated. YAML parsing uses PyYAML SafeLoader, including its scalar typing. Quote strings such as 'on', 'no' and numeric versions when they are meant as text.

## Installed discovery

Run `skillguard scan --installed` only if you want a read-only pass over default user skill folders. Missing locations are ignored. A missing selection returns an input error. The scanner skips aliases and rejects linked location roots. Repeated copies count as separate skill files. Counts do not establish host registration or unique names.

| User directory | Automatic policy |
| --- | --- |
| ~/.agents/skills | generic |
| ~/.codex/skills | codex |
| ~/.claude/skills | claude |
| ~/.hermes/skills | hermes |
| ~/.cursor/skills | cursor |
| ~/.openclaw/skills and ~/.openclaw/workspace/skills | openclaw |

With `--installed --profile codex`, only Codex and the shared ~/.agents/skills root are selected and both use Codex checks. Cursor and OpenClaw also include that shared root when selected. Claude and Hermes select only their corresponding locations. Explicit generic selects all locations using common rules.

Discovery walks bounded directory metadata first. A second pass reads only files underneath folders containing a regular SKILL.md. A misplaced SKILL.md at the top level of the registry is reported without opening unrelated files. Top-level hidden entries except .system, plugin caches, project-specific paths outside the listed locations, customized host paths and unrelated registry files are outside this inventory. The walker does not follow symbolic links. Inspect a known trusted target directly if you need to cover it. An installed scan is a point-in-time convenience, not a snapshot. Stop installers and updates during inspection. Use separately staged content for release review.

## Understanding a result

- **Potential credential** means that a recognizable text pattern matched. The value is not shown. Review privately. If a real key has been exposed, revoke or rotate it at its provider and investigate the exposure.
- **Sensitive path** and **download-execute** identify text that needs closer review. Even a sample command in SKILL.md may be read as an instruction. These errors do not imply that the command ran.
- **Network, environment, process, deletion and permission indicators** are warnings. Confirm what inputs are passed to external programs, what data leaves the machine and which files could change. Review examples and tests in context.
- **Instruction override, private reference, direction control or MCP tools** are prompts for human review. Check the actual scope, whether the instruction is an example, how hidden formatting affects what you see, and which servers or tools might be used. The wording checks recognize a small set of English and Thai phrases. They do not classify arbitrary prompts.
- **Binary, nested archive, excluded directory, macOS sidecar or link** means that content was not fully inspected. Hashing binary files allows future byte comparisons. It does not reveal their behavior.
- **Large or unsafe inputs** are rejected instead of silently counted as reviewed. Split the collection, remove generated files from a separate staging copy, or inspect oversized assets independently. Do not remove findings from the original just to obtain a pass.

For collections, review the highlighted skills with errors first. The JSON by_skill list assigns each finding to the nearest containing skill folder. Missing or shared paths can remain unassigned, and nested folders have separate counts. A zero in this list is never permission to run an individual skill. Inspect the full findings and any exclusions.

Checks run on selected script extensions, shebang files, Makefiles, Dockerfiles, metadata and certain inline command forms. Credential patterns are applied separately. Findings contain rule IDs and safe relative locations. No contents are passed through a shell. The static rules cannot resolve data flow, evaluate intent, follow dependencies or detect every prompt injection. Paths, code samples and lock files can also generate false positives.

## Migration from 0.1.4

The installed distribution name and baseline schema remain unchanged. To retain the previous Hermes length advisory pass `--profile hermes`. Legacy `check`, `manifest` and `verify` stay JSON-first. Findings may include a line number. New findings can change exit codes, especially in strict mode. An old baseline with paths now rejected by policy needs a private review. Never automatically accept the replacement.
