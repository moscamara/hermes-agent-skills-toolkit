"""Inspect skill bundles without executing their contents."""
import argparse
import hashlib
import json
import re
import sys
import stat
import unicodedata
from pathlib import Path

import yaml
from .filesystem import UnsafeFileError, TraversalError, is_link, walk_tree, read_regular_file
from .policy import MAX_PATH_LENGTH, PATTERNS, safe_relative

MAX_BYTES = 1_000_000
MAX_TOTAL_BYTES = 32_000_000
MAX_ENTRIES = 2000
MAX_DIRECTORY_DEPTH = 64
MAX_BASELINE_BYTES = 4_000_000
MAX_YAML_NODES = 1024
MAX_YAML_DEPTH = 32
SKIP_DIRS = {'.git', '.venv', '__pycache__', 'node_modules', '.pytest_cache'}
TEXT_SUFFIXES = {'.md', '.txt', '.py', '.js', '.ts', '.json', '.yaml', '.yml', '.toml', '.sh', '.ps1', '.env', '.ini', '.cfg'}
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
    if unsafe_metadata_text(meta):
        findings.append(issue(path, 'metadata-text',
                              'Metadata contains unsupported control or non-display characters.'))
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


def read_regular(path, maximum):
    """Use the same verified, bounded file reader for external baselines."""
    return read_regular_file(path, maximum)


def scan(root):
    root = Path(root)
    findings, manifest, skills = [], {}, 0
    total_bytes = 0
    portable_paths = set()
    traversal_messages = {
        'entry-limit': 'Directory entry budget exceeded; inspection incomplete.',
        'depth-limit': 'Directory depth budget exceeded; inspection incomplete.',
        'directory-changed': 'Directory changed during inspection; inspection incomplete.',
        'cross-device': 'Filesystem boundary crossed; inspection incomplete.',
        'walk-error': 'Could not safely read a directory; inspection incomplete.',
    }
    try:
        with walk_tree(root, max_entries=MAX_ENTRIES, max_depth=MAX_DIRECTORY_DEPTH,
                       skip_dirs=SKIP_DIRS, path_filter=safe_relative) as entries:
            for entry in entries:
                rel, info = entry.relative, entry.info
                if entry.error == 'unsafe-path':
                    findings.append(issue('[redacted path]', 'unsafe-path', 'Path is unsafe or contains a potential secret.'))
                    continue
                if entry.error is not None:
                    findings.append(issue(rel, 'read-error', 'Could not inspect entry.'))
                    continue
                portable_key = unicodedata.normalize('NFC', rel).casefold()
                if portable_key in portable_paths:
                    findings.append(issue(rel, 'path-collision', 'Paths collide under portable case or Unicode normalization.'))
                portable_paths.add(portable_key)
                if is_link(info):
                    findings.append(issue(rel, 'non-regular-file', 'Symbolic links and reparse points are not inspected.'))
                    continue
                if stat.S_ISDIR(info.st_mode):
                    if entry.name in SKIP_DIRS:
                        findings.append(issue(rel, 'excluded-directory', 'Directory excluded; inspect separately.', 'warning'))
                    continue
                if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
                    findings.append(issue(rel, 'non-regular-file', 'Special files and multiply linked files are not inspected.'))
                    continue
                is_skill = entry.name.casefold() == 'skill.md'
                if is_skill:
                    skills += 1
                    if entry.name != 'SKILL.md':
                        findings.append(issue(rel, 'skill-filename', 'Use the exact filename SKILL.md for portable skill discovery.'))
                if entry.name.lower() == '.env' or (entry.name.lower().startswith('.env.') and entry.name.lower() != '.env.example'):
                    findings.append(issue(rel, 'environment-file', 'Environment file may contain credentials.'))
                remaining = MAX_TOTAL_BYTES - total_bytes
                if remaining <= 0:
                    findings.append(issue('.', 'byte-budget', 'Total read budget exceeded; inspection incomplete.'))
                    break
                try:
                    data = entry.read(min(MAX_BYTES, remaining))
                except TraversalError:
                    raise
                except UnsafeFileError:
                    findings.append(issue(rel, 'non-regular-file', 'Links and special files are not inspected.'))
                    continue
                except (OSError, ValueError):
                    findings.append(issue(rel, 'read-error', 'Could not safely read file.'))
                    continue
                total_bytes += len(data)
                if total_bytes > MAX_TOTAL_BYTES:
                    findings.append(issue('.', 'byte-budget', 'Total read budget exceeded; inspection incomplete.'))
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
                    expected_text = Path(entry.name).suffix.lower() in TEXT_SUFFIXES or entry.name in {'Dockerfile', 'Makefile'}
                    findings.append(issue(rel, 'decode-error' if expected_text else 'unscanned-content',
                                          'File hashed but not text-scanned.', 'error' if expected_text else 'warning'))
                    continue
                if is_skill:
                    # Resolution is only a metadata label for a root-level
                    # SKILL.md. Traversal always receives the original root.
                    folder_name = Path(rel).parent.name if '/' in rel else root.resolve().name
                    findings.extend(validate_skill(body, rel, folder_name=folder_name))
                # One redacted finding per credential rule per file.
                outstanding = set(PATTERNS)
                for lineno, line in enumerate(body.splitlines(), 1):
                    for code in sorted(outstanding):
                        if PATTERNS[code].search(line):
                            findings.append(issue(rel, code, f'Potential secret at line {lineno}; value redacted.'))
                            outstanding.remove(code)
                    if not outstanding:
                        break
    except TraversalError as error:
        code = error.code if error.code in traversal_messages else 'walk-error'
        findings.append(issue('.', code, traversal_messages[code]))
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


def baseline_structure(text):
    """Reject container expansion before JSON allocates an object graph.

    A baseline has only the outer object and its flat files object. Quotes and
    escapes are tracked so brackets in ordinary path strings remain valid.
    The JSON decoder remains responsible for syntax and duplicate-key checks.
    """
    if not text.lstrip().startswith('{'):
        raise ValueError('invalid baseline structure')
    quoted = escaped = False
    depth = objects = members = 0
    for character in text:
        if quoted:
            if escaped:
                escaped = False
            elif character == '\\':
                escaped = True
            elif character == '"':
                quoted = False
        elif character == '"':
            quoted = True
        elif character in '[]':
            raise ValueError('baseline arrays are not supported')
        elif character == '{':
            depth += 1
            objects += 1
            if depth > 2 or objects > 2:
                raise ValueError('baseline container limit exceeded')
        elif character == '}':
            depth -= 1
            if depth < 0:
                raise ValueError('invalid baseline structure')
        elif character == ':':
            members += 1
            if members > MAX_ENTRIES + 2:
                raise ValueError('baseline entry limit exceeded')
    if quoted or depth:
        raise ValueError('invalid baseline structure')


def baseline_number(value):
    # No numeric value other than the format version is valid in this schema.
    if value != '1':
        raise ValueError('invalid baseline number')
    return 1


def load_baseline(path, root):
    if path.resolve().is_relative_to(root.resolve()):
        raise ValueError('baseline must be outside inspected directory')
    data = read_regular(path, MAX_BASELINE_BYTES)
    if len(data) > MAX_BASELINE_BYTES:
        raise ValueError('baseline exceeds size limit')
    text = data.decode('utf-8')
    baseline_structure(text)
    baseline = json.loads(text, object_pairs_hook=unique_json_pairs,
                          parse_int=baseline_number, parse_float=baseline_number,
                          parse_constant=baseline_number)
    if (not isinstance(baseline, dict) or set(baseline) != {'format', 'files'}
            or type(baseline['format']) is not int or baseline['format'] != 1
            or not isinstance(baseline['files'], dict) or len(baseline['files']) > MAX_ENTRIES):
        raise ValueError('invalid baseline manifest')
    if not all(safe_relative(k) and isinstance(v, str) and re.fullmatch(r'[0-9a-f]{64}', v)
               for k, v in baseline['files'].items()):
        raise ValueError('invalid baseline entries')
    portable_keys = {unicodedata.normalize('NFC', key).casefold() for key in baseline['files']}
    if len(portable_keys) != len(baseline['files']):
        raise ValueError('baseline paths collide')
    return baseline['files']


def compare(old, new):
    return {'added': sorted(new.keys() - old.keys()), 'removed': sorted(old.keys() - new.keys()),
            'changed': sorted(k for k in old.keys() & new.keys() if old[k] != new[k])}


def write_json_bytes(data):
    """Keep stdout JSON byte-stable across Windows newlines and locale settings."""
    binary = getattr(sys.stdout, 'buffer', None)
    if binary is None:
        # Supports callers that capture main() with a text-only in-memory sink.
        sys.stdout.write(data.decode('ascii'))
    else:
        binary.write(data)
        binary.flush()


class PrivateArgumentParser(argparse.ArgumentParser):
    """Do not echo arbitrary argument values into error logs."""

    def error(self, message):
        super().error("Invalid or missing arguments; use 'skillguard --help' for usage.")


def main(argv=None):
    parser = PrivateArgumentParser(prog='skillguard', description=__doc__)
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
        serialized = (json.dumps(output, indent=2, ensure_ascii=True) + '\n').encode('ascii')
        if args.command == 'manifest' and len(serialized) > MAX_BASELINE_BYTES:
            # Include the final newline and write the exact checked bytes so
            # platform newline translation cannot invalidate this bound.
            print(json.dumps([issue('.', 'baseline-size',
                                   'Manifest exceeds baseline size limit; split the staged collection.')]),
                  file=sys.stderr)
            return 1
        write_json_bytes(serialized)
        return int(errors)
    except (OSError, ValueError, OverflowError, RecursionError, RuntimeError) as err:
        print(f'Inspection failed: {type(err).__name__}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
