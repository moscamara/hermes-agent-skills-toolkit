"""Inspect skill bundles without executing their contents."""
import argparse
import hashlib
import json
import os
import re
import sys
import stat
import unicodedata
from pathlib import Path

import yaml

MAX_BYTES = 1_000_000
MAX_TOTAL_BYTES = 32_000_000
MAX_ENTRIES = 2000
MAX_BASELINE_BYTES = 4_000_000
MAX_PATH_LENGTH = 512
MAX_YAML_NODES = 1024
MAX_YAML_DEPTH = 32
SKIP_DIRS = {'.git', '.venv', '__pycache__', 'node_modules', '.pytest_cache'}
TEXT_SUFFIXES = {'.md', '.txt', '.py', '.js', '.ts', '.json', '.yaml', '.yml', '.toml', '.sh', '.ps1', '.env', '.ini', '.cfg'}
PATTERNS = {
    'private-key': re.compile(r'-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----'),
    # A token can be embedded in a filename or next to an underscore. Word
    # boundaries would miss those matches and could expose them in reports.
    'github-token': re.compile(r'(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})'),
    # Allow underscore-prefixed keys without matching words such as task-...
    'openai-key-like': re.compile(r'(?<![A-Za-z0-9])sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{30,}'),
    'telegram-token-like': re.compile(r'\d{8,12}:[A-Za-z0-9_-]{30,}'),
    'aws-key-like': re.compile(r'(?:AKIA|ASIA)[A-Z0-9]{16}'),
}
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


def validate_skill(text, path, folder_name=None):
    findings = []
    match = re.match(r'\A---\r?\n(.*?)\r?\n---\r?\n(.*)\Z', text, re.S)
    if not match:
        return [issue(path, 'frontmatter', 'Expected opening and closing YAML delimiters.')]
    try:
        if len(match[1]) > 16_384:
            raise ValueError('metadata too large')
        meta = yaml.load(match[1], Loader=UniqueLoader)
    except (yaml.YAMLError, ValueError, OverflowError, RecursionError,
            TypeError, KeyError, IndexError, AttributeError):
        # SafeLoader's built-in scalar constructors can raise these native
        # exceptions for malformed explicit tags. Never echo parser errors:
        # their messages may contain the untrusted input (including secrets).
        return [issue(path, 'frontmatter-yaml', 'Invalid or unsupported YAML metadata.')]
    if not isinstance(meta, dict):
        return [issue(path, 'frontmatter-mapping', 'Metadata must be a mapping.')]
    name, description = meta.get('name'), meta.get('description')
    if not isinstance(name, str) or len(name) > 64 or not NAME.fullmatch(name):
        findings.append(issue(path, 'name', 'Use a lowercase hyphenated skill name of up to 64 characters.'))
    elif name != (Path(path).parent.name if folder_name is None else folder_name):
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


def is_link(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0))


def safe_relative(path):
    return (isinstance(path, str) and 0 < len(path) <= MAX_PATH_LENGTH
            and not any(unicodedata.category(c) in {'Cc', 'Cf', 'Cs', 'Zl', 'Zp'} for c in path)
            and '\\' not in path and ':' not in path
            and all(part not in ('', '.', '..') for part in path.split('/'))
            and not any(pattern.search(path) for pattern in PATTERNS.values()))


class UnsafeFileError(ValueError):
    """An entry is a link or special file rather than a single regular file."""


def read_regular(path, maximum):
    """Bounded regular-file read; do not open known links or special files."""
    before = path.lstat()
    if is_link(before) or not stat.S_ISREG(before.st_mode) or before.st_nlink > 1:
        raise UnsafeFileError('unsafe file')
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
    fd = os.open(path, flags)
    try:
        after = os.fstat(fd)
        if not stat.S_ISREG(after.st_mode) or after.st_nlink > 1:
            raise UnsafeFileError('unsafe file')
        if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
            raise ValueError('file changed during inspection')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            data = stream.read(maximum + 1)
        final = os.fstat(fd)
        if (after.st_size, after.st_mtime_ns) != (final.st_size, final.st_mtime_ns):
            raise ValueError('file changed during inspection')
        return data
    finally:
        os.close(fd)


def scan(root):
    root = Path(root)
    root_info = root.lstat()
    if is_link(root_info) or not stat.S_ISDIR(root_info.st_mode):
        raise ValueError('root must be a real directory')
    root = root.resolve()
    findings, manifest, skills = [], {}, 0
    pending = [root]
    entries = total_bytes = 0
    stop = False
    while pending and not stop:
        directory = pending.pop()
        try:
            info = directory.lstat()
            if is_link(info) or not stat.S_ISDIR(info.st_mode):
                findings.append(issue('.', 'directory-changed', 'Directory changed during inspection.'))
                continue
            with os.scandir(directory) as iterator:
                for entry in iterator:
                    entries += 1
                    if entries > MAX_ENTRIES:
                        findings.append(issue('.', 'entry-limit', 'Directory entry budget exceeded; inspection incomplete.'))
                        stop = True
                        break
                    p = Path(entry.path)
                    rel = p.relative_to(root).as_posix()
                    if not safe_relative(rel):
                        findings.append(issue('[redacted path]', 'unsafe-path', 'Path is unsafe or contains a potential secret.'))
                        continue
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except OSError:
                        findings.append(issue(rel, 'read-error', 'Could not inspect entry.'))
                        continue
                    if is_link(info):
                        findings.append(issue(rel, 'non-regular-file', 'Symbolic links and reparse points are not inspected.'))
                        continue
                    if stat.S_ISDIR(info.st_mode):
                        if entry.name in SKIP_DIRS:
                            findings.append(issue(rel, 'excluded-directory', 'Directory excluded; inspect separately.', 'warning'))
                        else:
                            pending.append(p)
                        continue
                    if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
                        findings.append(issue(rel, 'non-regular-file', 'Special files and multiply linked files are not inspected.'))
                        continue
                    if entry.name == 'SKILL.md':
                        skills += 1
                    if entry.name.lower() == '.env' or (entry.name.lower().startswith('.env.') and entry.name.lower() != '.env.example'):
                        findings.append(issue(rel, 'environment-file', 'Environment file may contain credentials.'))
                    remaining = MAX_TOTAL_BYTES - total_bytes
                    if remaining <= 0:
                        findings.append(issue('.', 'byte-budget', 'Total read budget exceeded; inspection incomplete.'))
                        stop = True
                        break
                    try:
                        data = read_regular(p, min(MAX_BYTES, remaining))
                    except UnsafeFileError:
                        # DirEntry.stat() can omit link counts on Windows;
                        # preserve the classification from authoritative reads.
                        findings.append(issue(rel, 'non-regular-file', 'Links and special files are not inspected.'))
                        continue
                    except (OSError, ValueError):
                        findings.append(issue(rel, 'read-error', 'Could not safely read file.'))
                        continue
                    total_bytes += len(data)
                    if total_bytes > MAX_TOTAL_BYTES:
                        findings.append(issue('.', 'byte-budget', 'Total read budget exceeded; inspection incomplete.'))
                        stop = True
                        break
                    if len(data) > MAX_BYTES:
                        findings.append(issue(rel, 'size-limit', 'File exceeds inspection limit; review separately.'))
                        continue
                    manifest[rel] = hashlib.sha256(data).hexdigest()
                    try:
                        body = data.decode('utf-8')
                        if '\x00' in body:
                            raise UnicodeError('binary content')
                    except UnicodeError:
                        expected_text = p.suffix.lower() in TEXT_SUFFIXES or entry.name in {'SKILL.md', 'Dockerfile', 'Makefile'}
                        findings.append(issue(rel, 'decode-error' if expected_text else 'unscanned-content',
                                              'File hashed but not text-scanned.', 'error' if expected_text else 'warning'))
                        continue
                    if entry.name == 'SKILL.md':
                        findings.extend(validate_skill(body, rel, folder_name=p.parent.name))
                    # Check all UTF-8 files, regardless of their extension. One finding per rule per file.
                    outstanding = set(PATTERNS)
                    for lineno, line in enumerate(body.splitlines(), 1):
                        for code in sorted(outstanding):
                            if PATTERNS[code].search(line):
                                findings.append(issue(rel, code, f'Potential secret at line {lineno}; value redacted.'))
                                outstanding.remove(code)
                        if not outstanding:
                            break
        except OSError:
            findings.append(issue('.', 'walk-error', 'Could not read a directory.'))
    if skills == 0:
        findings.append(issue('.', 'no-skills', 'No SKILL.md files found.'))
    findings.sort(key=lambda x: (x['path'], x['code'], x['message']))
    return {'skills': skills, 'files': len(manifest), 'findings': findings, 'manifest': dict(sorted(manifest.items()))}


def unique_json_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate manifest key')
        result[key] = value
    return result


def load_baseline(path, root):
    if path.resolve().is_relative_to(root.resolve()):
        raise ValueError('baseline must be outside inspected directory')
    data = read_regular(path, MAX_BASELINE_BYTES)
    if len(data) > MAX_BASELINE_BYTES:
        raise ValueError('baseline exceeds size limit')
    baseline = json.loads(data.decode('utf-8'), object_pairs_hook=unique_json_pairs)
    if (not isinstance(baseline, dict) or set(baseline) != {'format', 'files'}
            or type(baseline['format']) is not int or baseline['format'] != 1
            or not isinstance(baseline['files'], dict) or len(baseline['files']) > MAX_ENTRIES):
        raise ValueError('invalid baseline manifest')
    if not all(safe_relative(k) and isinstance(v, str) and re.fullmatch(r'[0-9a-f]{64}', v)
               for k, v in baseline['files'].items()):
        raise ValueError('invalid baseline entries')
    return baseline['files']


def compare(old, new):
    return {'added': sorted(new.keys() - old.keys()), 'removed': sorted(old.keys() - new.keys()),
            'changed': sorted(k for k in old.keys() & new.keys() if old[k] != new[k])}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for command in ('check', 'manifest', 'verify'):
        p = sub.add_parser(command)
        p.add_argument('root', type=Path)
        p.add_argument('--strict', action='store_true', help='Fail on warnings as well as errors.')
        if command == 'verify':
            p.add_argument('baseline', type=Path)
    args = parser.parse_args(argv)
    try:
        result = scan(args.root)
        errors = any(x['severity'] == 'error' or args.strict for x in result['findings'])
        if args.command == 'manifest':
            if result['findings']:
                print(json.dumps(result['findings'], indent=2), file=sys.stderr)
            if errors:
                return 1
            output = {'format': 1, 'files': result['manifest']}
        elif args.command == 'verify':
            baseline = load_baseline(args.baseline, args.root)
            output = {'changes': compare(baseline, result['manifest']), 'findings': result['findings']}
            errors = errors or any(output['changes'].values())
        else:
            output = {k: v for k, v in result.items() if k != 'manifest'}
        print(json.dumps(output, indent=2, ensure_ascii=True))
        return int(errors)
    except (OSError, ValueError, OverflowError, RecursionError, RuntimeError) as err:
        print(f'Inspection failed: {type(err).__name__}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
