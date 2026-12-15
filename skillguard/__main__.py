"""Inspect skill bundles without executing their contents."""
import argparse
import hashlib
import json
import re
import sys
import stat
import unicodedata
from pathlib import Path

from . import __version__, archive
from .report import OutputError, quantity, render, report, write_new
from .filesystem import UnsafeFileError, TraversalError, is_link, walk_tree, read_regular_file
from .installed import INSTALLED_BYTES, installed_entries, scan_installed
from .metadata import PROFILES, issue, validate_codex_config, validate_skill
from .policy import inspectable_path, private_component, safe_relative
from .review import ARCHIVES, SCRIPTS, appledouble, review_text

MAX_BYTES = 1_000_000
MAX_TOTAL_BYTES = 32_000_000
MAX_ENTRIES = 2000
MAX_DIRECTORY_DEPTH = 64
MAX_BASELINE_BYTES = 4_000_000
SKIP_DIRS = {'.git', '.venv', '__pycache__', 'node_modules', '.pytest_cache'}
TEXT_SUFFIXES = {'.md', '.txt', '.py', '.js', '.ts', '.json', '.yaml', '.yml', '.toml', '.sh', '.ps1', '.env', '.ini', '.cfg'}


def read_regular(path, maximum):
    """Use the same verified, bounded file reader for external baselines."""
    return read_regular_file(path, maximum)


def scan(root, *, profile='generic', installed=False):
    root = Path(root)
    if profile not in PROFILES or private_component(root.name):
        raise ValueError('Unsupported profile or protected root.')
    info = root.lstat()
    zipped = stat.S_ISREG(info.st_mode) and root.suffix.casefold() in ('.zip', '.skill')
    findings, manifest, skill_paths = [], {}, []
    total_bytes = 0
    byte_budget = INSTALLED_BYTES if installed else MAX_TOTAL_BYTES
    portable_paths = set()
    traversal_messages = {
        **archive.MESSAGES,
        'entry-limit': 'Directory entry budget exceeded; inspection incomplete.',
        'depth-limit': 'Directory depth budget exceeded; inspection incomplete.',
        'directory-changed': 'Directory changed during inspection; inspection incomplete.',
        'cross-device': 'Filesystem boundary crossed; inspection incomplete.',
        'walk-error': 'Could not safely read a directory; inspection incomplete.',
    }
    try:
        if installed:
            stream = installed_entries(root, skip_dirs=SKIP_DIRS, max_depth=MAX_DIRECTORY_DEPTH)
        elif zipped:
            stream = archive.archive_entries(root, max_entries=MAX_ENTRIES, max_depth=MAX_DIRECTORY_DEPTH,
                                             max_bytes=MAX_BYTES, max_total=MAX_TOTAL_BYTES, skip_dirs=SKIP_DIRS)
        else:
            stream = walk_tree(root, max_entries=MAX_ENTRIES, max_depth=MAX_DIRECTORY_DEPTH,
                               skip_dirs=SKIP_DIRS, path_filter=inspectable_path)
        with stream as entries:
            for entry in entries:
                rel, info = entry.relative, entry.info
                if entry.error == 'installed-marker':
                    findings.append(issue(rel, 'installed-marker',
                                          'Expected a regular SKILL.md inside a named skill directory. Not read.'))
                    continue
                if entry.error == 'unsafe-path':
                    if safe_relative(rel) and private_component(entry.name):
                        code = 'environment-file' if entry.name.casefold().startswith('.env') else 'credential-store'
                        findings.append(issue(rel, code, 'Potential credential store. Not opened or hashed.'))
                    else:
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
                    if installed:
                        findings.append(issue(rel, 'installed-link', 'Link skipped. Inspect its trusted source separately.', 'warning'))
                    else:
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
                    skill_paths.append(rel)
                    if entry.name != 'SKILL.md':
                        findings.append(issue(rel, 'skill-filename', 'Use the exact filename SKILL.md for portable skill discovery.'))
                remaining = byte_budget - total_bytes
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
                if total_bytes > byte_budget:
                    findings.append(issue('.', 'byte-budget', 'Total read budget exceeded; inspection incomplete.'))
                    break
                if len(data) > MAX_BYTES:
                    findings.append(issue(rel, 'size-limit', 'File exceeds inspection limit; review separately.'))
                    continue
                manifest[rel] = hashlib.sha256(data).hexdigest()
                if appledouble(entry.name, data):
                    findings.append(issue(rel, 'appledouble', 'macOS metadata hashed but not text-scanned.', 'warning'))
                    continue
                if entry.name.casefold().endswith(ARCHIVES) or data.startswith(b'PK\x03\x04'):
                    findings.append(issue(rel, 'nested-archive', 'Archive hashed but not unpacked. Inspect separately.', 'warning'))
                try:
                    body = data.decode('utf-8')
                    if '\x00' in body:
                        raise UnicodeError('binary content')
                except UnicodeError:
                    expected_text = Path(entry.name).suffix.lower() in TEXT_SUFFIXES | SCRIPTS or entry.name in {'Dockerfile', 'Makefile'}
                    findings.append(issue(rel, 'decode-error' if expected_text else 'unscanned-content',
                                          'File hashed but not text-scanned.', 'error' if expected_text else 'warning'))
                    continue
                if is_skill:
                    # Resolution is only a metadata label for a root-level
                    # SKILL.md. Traversal always receives the original root.
                    folder_name = Path(rel).parent.name if '/' in rel or zipped else root.resolve().name
                    findings.extend(validate_skill(body, rel, folder_name=folder_name, profile=profile))
                elif profile == 'codex' and rel.split('/')[-2:] == ['agents', 'openai.yaml']:
                    findings.extend(validate_codex_config(body, rel))
                findings.extend(review_text(rel, body, is_skill))
    except TraversalError as error:
        code = error.code if error.code in traversal_messages else 'walk-error'
        findings.append(issue('.', code, traversal_messages[code]))
    if not installed and not skill_paths and not any(x['code'].startswith('archive-') for x in findings):
        findings.append(issue('.', 'no-skills', 'No SKILL.md files found.'))
    findings.sort(key=lambda x: (x['path'], x['code'], x['message']))
    return {'skills': len(skill_paths), 'skill_paths': sorted(skill_paths), 'files': len(manifest),
            'findings': findings, 'manifest': dict(sorted(manifest.items()))}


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
    if private_component(path.name):
        raise ValueError('Protected path.')
    if path.resolve().is_relative_to(root.resolve()) or (root.is_dir() and
            any(root.samefile(parent) for parent in path.resolve().parents)):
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


def write_stdout(data):
    """Keep stdout JSON byte-stable across Windows newlines and locale settings."""
    binary = getattr(sys.stdout, 'buffer', None)
    if binary is None:
        # Supports callers that capture main() with a text-only in-memory sink.
        sys.stdout.write(data.decode('utf-8'))
    else:
        binary.write(data)
        binary.flush()


class PrivateArgumentParser(argparse.ArgumentParser):
    """Do not echo arbitrary argument values into error logs."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs, allow_abbrev=False)

    def error(self, message):
        super().error("Invalid or missing arguments; use 'skillguard --help' for usage.")


def _options(parser, *, output=False, discovery=False):
    target = parser.add_mutually_exclusive_group(required=True) if discovery else parser
    target.add_argument('root', type=Path, nargs='?' if discovery else None,
                        help='Skill directory, collection, .zip or .skill archive.')
    if discovery:
        target.add_argument('--installed', action='store_true', help='Read known user skill folders only.')
    parser.add_argument('--profile', choices=PROFILES, default=None if discovery else 'generic',
                        help='Metadata policy (default: generic, or per-location with --installed).')
    parser.add_argument('--strict', action='store_true', help='Fail on warnings as well as errors.')
    if output:
        parser.add_argument('--format', choices=('text', 'json', 'html'), default='text')
        parser.add_argument('--output', type=Path, help='New report file outside the inspected location.')


def arguments(argv):
    parser = PrivateArgumentParser(prog='skillguard', description=__doc__,
                                   epilog='Start with: skillguard scan ./skills')
    parser.add_argument('--version', action='version', version=f'SkillGuard {__version__}')
    sub = parser.add_subparsers(dest='command', required=True)
    _options(sub.add_parser('scan', help='Review skills locally. No execution or network.'), output=True, discovery=True)
    baseline = sub.add_parser('baseline', help='Save or verify an external SHA-256 baseline.')
    actions = baseline.add_subparsers(dest='action', required=True)
    for action, help_text in [('create', 'Save a new baseline without overwriting a file.'),
                              ('verify', 'Compare with an existing baseline.')]:
        child = actions.add_parser(action, help=help_text)
        _options(child, output=action == 'verify')
        child.add_argument('baseline', type=Path, help='Baseline JSON outside the inspected location.')
    for command, help_text in [('check', 'Print a JSON review.'), ('manifest', 'Print a JSON baseline.'),
                               ('verify', 'Print JSON changes and findings.')]:
        child = sub.add_parser(command, help=help_text)
        _options(child)
        if command == 'verify':
            child.add_argument('baseline', type=Path)
    return parser.parse_args(argv)


def _manifest(result, rejected, destination, roots):
    if result['findings']:
        print(json.dumps(result['findings'], indent=2), file=sys.stderr)
    if rejected:
        return 1
    output = {'format': 1, 'files': result['manifest']}
    serialized = (json.dumps(output, indent=2, ensure_ascii=True) + '\n').encode('ascii')
    if len(serialized) > MAX_BASELINE_BYTES:
        print(json.dumps([issue('.', 'baseline-size',
                               'Manifest exceeds baseline size limit; split the staged collection.')]),
              file=sys.stderr)
        return 1
    if destination is None:
        write_stdout(serialized)
    else:
        write_new(destination, serialized, roots)
        print(f"Baseline saved for {quantity(result['files'], 'file')}. Retain it separately.")
    return 0


def main(argv=None):
    args = arguments(argv)
    try:
        legacy = args.command in ('check', 'manifest', 'verify')
        action = args.action if args.command == 'baseline' else args.command
        if args.command == 'scan' and args.installed:
            args.profile = args.profile or 'auto'
            try:
                result, roots = scan_installed(args.profile, scan)
            except FileNotFoundError:
                print('No installed skill locations found. Use scan with an explicit folder.', file=sys.stderr)
                return 2
        else:
            args.profile = args.profile or 'generic'
            roots = [args.root]
            result = scan(args.root, profile=args.profile)
        if action in ('manifest', 'create'):
            rejected = any(x['severity'] == 'error' or args.strict
                           or (action == 'create' and x['code'] == 'excluded-directory')
                           for x in result['findings'])
            return _manifest(result, rejected, args.baseline if action == 'create' else None, roots)
        changes = None
        if action == 'verify':
            if not legacy:
                for item in result['findings']:
                    if item['code'] == 'excluded-directory':
                        item['severity'] = 'error'
            try:
                baseline = load_baseline(args.baseline, args.root)
            except (OSError, ValueError, OverflowError, RecursionError, RuntimeError):
                print('Cannot read baseline. Use a valid external SkillGuard manifest.', file=sys.stderr)
                return 2
            changes = compare(baseline, result['manifest'])
        data, status = report(result, args.profile, args.strict, changes=changes)
        if legacy:
            keys = ('changes', 'findings') if changes is not None else ('skills', 'files', 'findings')
            write_stdout(render({key: data[key] for key in keys}, 'json'))
        elif args.output is None:
            write_stdout(render(data, args.format))
        else:
            write_new(args.output, render(data, args.format), roots)
            print(f"{data['status']}  Report saved. {quantity(result['skills'], 'skill')}, "
                  f"{quantity(result['files'], 'file')} hashed.")
        return status
    except OutputError as error:
        print(str(error), file=sys.stderr)
        return 2
    except (OSError, ValueError, OverflowError, RecursionError, RuntimeError):
        print('Inspection failed. Check the input type, location and read permissions.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
