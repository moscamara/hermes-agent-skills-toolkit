"""Inspect skill bundles without executing their contents."""
import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

import yaml

MAX_BYTES = 1_000_000
SKIP_DIRS = {'.git', '.venv', '__pycache__', 'node_modules', '.pytest_cache'}
TEXT_SUFFIXES = {'.md', '.txt', '.py', '.js', '.ts', '.json', '.yaml', '.yml', '.toml', '.sh', '.ps1', '.env', '.ini', '.cfg'}
PATTERNS = {
    'private-key': re.compile(r'-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----'),
    'github-token': re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b'),
    'openai-key-like': re.compile(r'\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{30,}\b'),
    'telegram-token-like': re.compile(r'\b\d{8,12}:[A-Za-z0-9_-]{30,}\b'),
    'aws-key-like': re.compile(r'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b'),
}
NAME = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')

class UniqueLoader(yaml.SafeLoader):
    """Reject duplicate mapping keys and YAML aliases in untrusted metadata."""
    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):
            raise yaml.YAMLError('aliases are not supported')
        return super().compose_node(parent, index)

    def construct_mapping(self, node, deep=False):
        keys = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str) or key in keys:
                raise yaml.YAMLError('mapping keys must be unique strings')
            keys.add(key)
        return super().construct_mapping(node, deep=deep)


def issue(path, code, message, severity='error'):
    return {'path': path, 'code': code, 'severity': severity, 'message': message}


def validate_skill(text, path):
    findings = []
    match = re.match(r'\A---\r?\n(.*?)\r?\n---\r?\n(.*)\Z', text, re.S)
    if not match:
        return [issue(path, 'frontmatter', 'Expected opening and closing YAML delimiters.')]
    try:
        if len(match[1]) > 16_384:
            raise ValueError('metadata too large')
        meta = yaml.load(match[1], Loader=UniqueLoader)
    except (yaml.YAMLError, ValueError, RecursionError):
        return [issue(path, 'frontmatter-yaml', 'Invalid or unsupported YAML metadata.')]
    if not isinstance(meta, dict):
        return [issue(path, 'frontmatter-mapping', 'Metadata must be a mapping.')]
    name, description = meta.get('name'), meta.get('description')
    if not isinstance(name, str) or len(name) > 64 or not NAME.fullmatch(name):
        findings.append(issue(path, 'name', 'Use a lowercase hyphenated skill name of up to 64 characters.'))
    elif name != Path(path).parent.name:
        findings.append(issue(path, 'folder-name', 'Skill name must match its containing directory.'))
    if not isinstance(description, str) or not description.strip() or len(description) > 1024:
        findings.append(issue(path, 'description', 'Description must be nonempty text, up to 1024 characters.'))
    elif len(description) > 60:
        findings.append(issue(path, 'description-length', 'Consider a description of 60 characters or less for Hermes.', 'warning'))
    if not match[2].strip():
        findings.append(issue(path, 'empty-body', 'Skill instructions are missing.'))
    if len(text) > 100_000:
        findings.append(issue(path, 'skill-size', 'Skill exceeds the 100,000-character limit.'))
    return findings


def scan(root):
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('root must be a real directory')
    root = root.resolve()
    findings, manifest, skills = [], {}, 0
    def walk_error(err):
        findings.append(issue('.', 'walk-error', 'Could not read a directory.'))
    for directory, dirs, files in os.walk(root, followlinks=False, onerror=walk_error):
        base = Path(directory)
        for d in sorted(dirs):
            p = base / d
            if p.is_symlink():
                findings.append(issue(p.relative_to(root).as_posix(), 'symlink', 'Symbolic links are not inspected.'))
                dirs.remove(d)
            elif d in SKIP_DIRS:
                dirs.remove(d)
        dirs.sort()
        for filename in sorted(files):
            p = base / filename
            rel = p.relative_to(root).as_posix()
            if p.is_symlink() or not p.is_file():
                findings.append(issue(rel, 'non-regular-file', 'Symbolic links and non-regular files are not inspected.'))
                continue
            if filename == 'SKILL.md':
                skills += 1
            if filename == '.env' or filename.startswith('.env.') and filename != '.env.example':
                findings.append(issue(rel, 'environment-file', 'Environment file may contain credentials.'))
            try:
                with p.open('rb') as stream:
                    data = stream.read(MAX_BYTES + 1)
            except OSError:
                findings.append(issue(rel, 'read-error', 'Could not read file.'))
                continue
            if len(data) > MAX_BYTES:
                findings.append(issue(rel, 'size-limit', 'File exceeds inspection limit; review separately.'))
                continue
            manifest[rel] = hashlib.sha256(data).hexdigest()
            if p.suffix.lower() not in TEXT_SUFFIXES and filename not in {'SKILL.md', 'Dockerfile', 'Makefile'}:
                findings.append(issue(rel, 'unscanned-content', 'File hashed but not text-scanned.', 'warning'))
                continue
            try:
                body = data.decode('utf-8')
            except UnicodeDecodeError:
                findings.append(issue(rel, 'decode-error', 'File is not valid UTF-8.'))
                continue
            if filename == 'SKILL.md':
                findings.extend(validate_skill(body, rel))
            for code, pattern in PATTERNS.items():
                for lineno, line in enumerate(body.splitlines(), 1):
                    if pattern.search(line):
                        findings.append(issue(rel, code, f'Potential secret at line {lineno}; value redacted.'))
    if skills == 0:
        findings.append(issue('.', 'no-skills', 'No SKILL.md files found.'))
    return {'skills': skills, 'files': len(manifest), 'findings': findings, 'manifest': dict(sorted(manifest.items()))}


def compare(old, new):
    return {'added': sorted(new.keys() - old.keys()), 'removed': sorted(old.keys() - new.keys()),
            'changed': sorted(k for k in old.keys() & new.keys() if old[k] != new[k])}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for command in ('check', 'manifest', 'verify'):
        p = sub.add_parser(command)
        p.add_argument('root', type=Path)
        if command == 'verify':
            p.add_argument('baseline', type=Path)
    args = parser.parse_args(argv)
    try:
        result = scan(args.root)
        errors = any(x['severity'] == 'error' for x in result['findings'])
        if args.command == 'manifest':
            if errors:
                print(json.dumps(result['findings'], indent=2), file=sys.stderr)
                return 1
            output = {'format': 1, 'files': result['manifest']}
        elif args.command == 'verify':
            with args.baseline.open(encoding='utf-8') as stream:
                baseline = json.load(stream)
            if not isinstance(baseline, dict) or baseline.get('format') != 1 or not isinstance(baseline.get('files'), dict):
                raise ValueError('invalid baseline manifest')
            if not all(isinstance(k, str) and isinstance(v, str) and re.fullmatch(r'[0-9a-f]{64}', v) for k, v in baseline['files'].items()):
                raise ValueError('invalid baseline entries')
            output = {'changes': compare(baseline['files'], result['manifest']), 'findings': result['findings']}
            errors = errors or any(output['changes'].values())
        else:
            output = {k: v for k, v in result.items() if k != 'manifest'}
        print(json.dumps(output, indent=2, ensure_ascii=True))
        return int(errors)
    except (OSError, ValueError, RecursionError) as err:
        print(f'Inspection failed: {type(err).__name__}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
