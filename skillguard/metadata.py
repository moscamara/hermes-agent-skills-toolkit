"""Bounded metadata checks. No custom YAML constructors or included files."""
import re
import unicodedata
from pathlib import PurePosixPath

import yaml

from .policy import safe_relative


PROFILES = ('generic', 'codex', 'claude', 'hermes', 'openclaw', 'cursor')
MAX_YAML_NODES = 1024
MAX_YAML_DEPTH = 32
NAME = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')


class UniqueLoader(yaml.SafeLoader):
    """Reject duplicate mapping keys and YAML aliases in untrusted metadata."""
    def __init__(self, stream):
        super().__init__(stream)
        self.node_count = 0
        self.depth = 0

    def compose_node(self, parent, index):
        self.node_count += 1
        self.depth += 1
        try:
            if self.node_count > MAX_YAML_NODES or self.depth > MAX_YAML_DEPTH:
                raise yaml.YAMLError('metadata complexity limit exceeded')
            if self.check_event(yaml.AliasEvent):
                raise yaml.YAMLError('aliases are not supported')
            return super().compose_node(parent, index)
        finally:
            self.depth -= 1

    def construct_mapping(self, node, deep=False):
        if not isinstance(node, yaml.MappingNode):
            raise yaml.YAMLError('expected a mapping node')
        keys = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str) or key in keys:
                raise yaml.YAMLError('mapping keys must be unique strings')
            keys.add(key)
        return super().construct_mapping(node, deep=deep)


def issue(path, code, message, severity='error'):
    return {'path': path, 'code': code, 'severity': severity, 'message': message}


def unsafe_metadata_text(value):
    """Inspect decoded YAML strings, including escaped control characters."""
    if isinstance(value, str):
        return any(character not in '\t\r\n'
                   and unicodedata.category(character) in {'Cc', 'Cf', 'Cs', 'Zl', 'Zp'}
                   for character in value)
    if isinstance(value, dict):
        return any(unsafe_metadata_text(key) or unsafe_metadata_text(item)
                   for key, item in value.items())
    if isinstance(value, (list, tuple, set)):
        return any(unsafe_metadata_text(item) for item in value)
    return False


def _mapping(text):
    if len(text) > 16_384:
        raise ValueError('metadata too large')
    try:
        return yaml.load(text, Loader=UniqueLoader)
    except (yaml.YAMLError, ValueError, OverflowError, RecursionError,
            TypeError, KeyError, IndexError, AttributeError):
        # YAML errors may contain arbitrary data, including credentials.
        raise ValueError('Invalid YAML') from None


def validate_codex_config(text, path):
    """Check selected fields of an optional agents/openai.yaml, without loading any assets."""
    try:
        config = _mapping(text)
        if not isinstance(config, dict) or unsafe_metadata_text(config):
            raise ValueError
        interface = config.get('interface', {})
        policy = config.get('policy', {})
        if not isinstance(interface, dict) or not isinstance(policy, dict):
            raise ValueError
    except ValueError:
        return [issue(path, 'codex-config', 'Expected bounded YAML with interface and policy mappings when present.')]
    findings = []
    dependencies = config.get('dependencies', {})
    tools = dependencies.get('tools', []) if isinstance(dependencies, dict) else None
    if not isinstance(tools, list) or any(
            not isinstance(tool, dict) or tool.get('type') != 'mcp'
            or not isinstance(tool.get('value'), str) or not tool['value'].strip()
            for tool in tools):
        findings.append(issue(path, 'codex-dependency', 'Expected dependencies.tools to list named MCP tools.'))
    elif tools:
        findings.append(issue(path, 'codex-tools', 'Review declared MCP tools, servers and permissions.', 'warning'))
    if not isinstance(policy.get('allow_implicit_invocation', True), bool):
        findings.append(issue(path, 'codex-policy', 'Use true or false for policy.allow_implicit_invocation.'))
    for key in ('icon_small', 'icon_large'):
        if key in interface:
            value = interface[key]
            if not isinstance(value, str) or not safe_relative(value.removeprefix('./')):
                findings.append(issue(path, 'codex-icon', f'Use a portable skill-relative path for {key}.'))
    for key in ('short_description', 'display_name', 'default_prompt'):
        if key in interface and not isinstance(interface[key], str):
            findings.append(issue(path, 'codex-interface', f'Use text for {key}.'))
    return findings


def _invalid_flag(value, profile):
    if isinstance(value, bool):
        return False
    if profile == 'claude':
        return str(value).lower() not in {'yes', 'no', 'on', 'off', '1', '0', 'true', 'false'}
    return True


def validate_skill(text, path, folder_name=None, *, profile='generic'):
    findings = []
    match = re.match(r'\A---\r?\n(.*?)^---(?:\r?\n|\Z)(.*)\Z', text, re.M | re.S)
    if not match:
        if profile != 'claude' or text.startswith('---'):
            return [issue(path, 'frontmatter', 'Expected opening and closing YAML delimiters.')]
        meta, instructions = {}, text
    else:
        try:
            meta = _mapping(match[1]) if match[1].strip() or profile != 'claude' else {}
        except ValueError:
            return [issue(path, 'frontmatter-yaml', 'Invalid or unsupported YAML metadata.')]
        instructions = match[2]
    if not isinstance(meta, dict):
        return [issue(path, 'frontmatter-mapping', 'Metadata must be a mapping.')]
    if unsafe_metadata_text(meta):
        findings.append(issue(path, 'metadata-text',
                              'Metadata contains unsupported control or non-display characters.'))
    folder = PurePosixPath(path).parent.name if folder_name is None else folder_name
    name = meta.get('name', folder if profile in ('claude', 'openclaw') else None)
    if not isinstance(name, str) or len(name) > 64 or not NAME.fullmatch(name):
        findings.append(issue(path, 'name', 'Use a lowercase hyphenated skill name of up to 64 characters.'))
    elif profile not in ('claude', 'openclaw') and folder and name != folder:
        findings.append(issue(path, 'folder-name', 'Skill name must match its containing directory.'))
    if profile == 'claude' and folder.casefold() == 'synced':
        findings.append(issue(path, 'claude-reserved', 'The folder name synced is reserved by Claude Code.'))
    description = meta.get('description')
    if profile != 'claude' or 'description' in meta:
        limit = 1536 if profile == 'claude' else 1024
        if not isinstance(description, str) or not description.strip():
            findings.append(issue(path, 'description', 'Description must be nonempty text.'))
        elif len(description) > limit:
            if profile == 'claude':
                findings.append(issue(path, 'description-length', 'Long Claude descriptions may be truncated.', 'warning'))
            else:
                findings.append(issue(path, 'description', 'Description exceeds 1,024 characters.'))
        elif profile == 'hermes' and len(description) > 60:
            findings.append(issue(path, 'description-length',
                                  'Local Hermes guideline: consider 60 or fewer characters.', 'warning'))
        elif profile == 'codex' and (description.strip().startswith('[TODO:') or '<' in description or '>' in description):
            findings.append(issue(path, 'codex-description', 'Replace placeholders and avoid angle brackets in the description.'))
    if 'compatibility' in meta:
        value = meta['compatibility']
        if not isinstance(value, str) or not value.strip() or len(value) > 500:
            findings.append(issue(path, 'compatibility', 'Use 1 to 500 characters of compatibility information.'))
    if 'metadata' in meta and not isinstance(meta['metadata'], dict):
        findings.append(issue(path, 'metadata', 'Expected a metadata mapping.'))
    if profile in ('claude', 'cursor', 'openclaw'):
        flags = ('disable-model-invocation',) if profile == 'cursor' else ('disable-model-invocation', 'user-invocable')
        for flag in flags:
            if flag in meta and _invalid_flag(meta[flag], profile):
                findings.append(issue(path, 'invocation-flag', f'Use a boolean for {flag}.'))
    if meta.get('allowed-tools') or (meta.get('command-dispatch') == 'tool' and meta.get('command-tool')):
        findings.append(issue(path, 'tool-access', 'Review the requested tools and automatic permissions.', 'warning'))
    if 'hooks' in meta:
        findings.append(issue(path, 'skill-hooks', 'Review hook actions before enabling this skill.', 'warning'))
    if profile == 'claude':
        if meta.get('shell', 'bash') not in ('bash', 'powershell'):
            findings.append(issue(path, 'claude-shell', 'Use bash or powershell.'))
        if 'hooks' in meta and not isinstance(meta['hooks'], dict):
            findings.append(issue(path, 'claude-hooks', 'Use a mapping for hooks.'))
    if profile == 'openclaw' and meta.get('command-dispatch') == 'tool':
        tool = meta.get('command-tool')
        if not isinstance(tool, str) or not tool.strip():
            findings.append(issue(path, 'openclaw-command', 'Specify the tool for direct command dispatch.'))
    if not instructions.strip():
        findings.append(issue(path, 'empty-body', 'Skill instructions are missing.'))
    if len(text) > 100_000:
        findings.append(issue(path, 'skill-size', 'Skill exceeds the 100,000-character limit.'))
    return findings
