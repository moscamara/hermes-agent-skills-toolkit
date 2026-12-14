"""Scan indexed source with detect-secrets; run with python -I.

Candidate files are data: the scanner runs with Python isolation and credential
verification disabled. This gate does not make running an untrusted repo's own
CI safe, and it does not audit Git history. No scanner output or filenames are
printed, including on errors. Copied bytes must exactly match indexed Git blobs;
unstaged edits, CRLF conversions and clean-filter differences are rejected.
"""
import sys

# Refuse direct unisolated startup before importing shadowable standard-library
# modules. Importing this reviewed module in the test suite remains supported.
if __name__ == '__main__' and not sys.flags.isolated:
    print('Use python -I scripts/security_checks.py to run this gate.', file=sys.stderr)
    raise SystemExit(2)

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import unicodedata


ROOT = Path(__file__).resolve().parents[1]


def reviewed_module(name, directory='skillguard'):
    """Load only an explicit reviewed helper; never add source to sys.path."""
    specification = importlib.util.spec_from_file_location(
        '_skillguard_gate_' + name, ROOT / directory / (name + '.py'))
    module = importlib.util.module_from_spec(specification)
    sys.modules[specification.name] = module
    specification.loader.exec_module(module)
    return module


safe_relative = reviewed_module('policy').safe_relative
filesystem = reviewed_module('filesystem')
is_link, walk_tree = filesystem.is_link, filesystem.walk_tree
run_bounded = reviewed_module('process_limits', 'scripts').run_bounded
tool_environment = reviewed_module('tool_environment', 'scripts')
isolated_tool_environment = tool_environment.isolated_tool_environment
private_tool_directory = tool_environment.private_tool_directory
trusted_git_candidates = tool_environment.trusted_git_candidates


MAX_FILES = 512
MAX_FILE_BYTES = 2_000_000
MAX_TOTAL_BYTES = 16_000_000
MAX_OUTPUT_BYTES = 4_000_000
PROCESS_TIMEOUT = 60
FORBIDDEN_DIRECTORIES = {
    '.git', '.venv', 'venv', '__pycache__', '.pytest_cache', 'node_modules',
    'build', 'dist', 'tmp', 'temp',
}
# Reject common local credential stores even when force-added or populated
# with low-entropy values. The sample file still goes through all detectors.
PRIVATE_NAMES = {
    '.ssh', '.aws', '.azure', '.gnupg', '.hermes', '.kube', '.docker',
    '.netrc', '_netrc', '.npmrc', '.pypirc', '.git-credentials', '.envrc',
    'id_rsa', 'id_dsa', 'id_ecdsa', 'id_ed25519', 'credentials.json',
    'application_default_credentials.json', 'service-account.json', 'secrets.json',
}
PRIVATE_SUFFIXES = ('.pem', '.key', '.p12', '.pfx', '.jks', '.kdbx')


def private_component(name):
    name = name.casefold()
    return (name in PRIVATE_NAMES or name.endswith(PRIVATE_SUFFIXES)
            or name == '.env' or (name.startswith('.env.') and name != '.env.example'))


PLUGIN_NAMES = frozenset('''
ArtifactoryDetector AWSKeyDetector AzureStorageKeyDetector Base64HighEntropyString
BasicAuthDetector CloudantDetector DiscordBotTokenDetector GitHubTokenDetector
GitLabTokenDetector HexHighEntropyString IbmCloudIamDetector IbmCosHmacDetector
IPPublicDetector JwtTokenDetector KeywordDetector MailchimpDetector NpmDetector
OpenAIDetector PrivateKeyDetector PypiTokenDetector SendGridDetector SlackDetector
SoftlayerDetector SquareOAuthDetector StripeDetector TelegramBotTokenDetector
TwilioKeyDetector
'''.split())
FILTER_NAMES = frozenset(
    'detect_secrets.filters.heuristic.' + name for name in (
        'is_indirect_reference', 'is_likely_id_string', 'is_not_alphanumeric_string',
        'is_potential_uuid', 'is_prefixed_with_dollar_sign', 'is_sequential_string',
        'is_templated_secret',
    )
)
# Removing verification/allowlist/filename filters does not disable detectors.
SCANNER_RUNNER = '''
import json
from pathlib import Path
from importlib.metadata import version
from detect_secrets import SecretsCollection
from detect_secrets.core import baseline
from detect_secrets.settings import default_settings

if version('detect-secrets') != '1.5.0':
    raise RuntimeError('Unexpected scanner version.')
with default_settings() as settings:
    settings.disable_filters(
        'detect_secrets.filters.common.is_ignored_due_to_verification_policies',
        'detect_secrets.filters.allowlist.is_line_allowlisted',
        'detect_secrets.filters.heuristic.is_non_text_file',
        'detect_secrets.filters.heuristic.is_lock_file',
        'detect_secrets.filters.heuristic.is_swagger_file',
    )
    secrets = SecretsCollection()
    submitted = []
    for path in sorted(Path('.').rglob('*')):
        if path.is_file():
            secrets.scan_file(path.as_posix())
            submitted.append(path.as_posix())
    report = baseline.format_for_output(secrets)
    report['submitted'] = submitted
    print(json.dumps(report))
'''


class GateFailure(ValueError):
    """A failure whose details must not be copied into CI logs."""


class UnstagedSource(GateFailure):
    """The worktree is not the exact indexed source this gate checks."""


def require(condition):
    if not condition:
        raise GateFailure('Security check could not complete.')


def captured_command(command, cwd):
    """Bound output while produced and never echo captured child diagnostics."""
    with isolated_tool_environment() as environment:
        returncode, data, errors = run_bounded(
            command, cwd=cwd, env=environment, timeout=PROCESS_TIMEOUT,
            max_output_bytes=MAX_OUTPUT_BYTES,
        )
    require(returncode == 0 and not errors and len(data) <= MAX_OUTPUT_BYTES)
    return data


def git_executable(root):
    """Resolve a system Git without consulting the caller's PATH."""
    root = Path(root).resolve()
    for candidate in trusted_git_candidates():
        candidate = Path(candidate)
        if not candidate.is_absolute():
            continue
        try:
            executable = candidate.resolve(strict=True)
        except OSError:
            continue
        if (executable.is_file() and os.access(executable, os.X_OK)
                and not executable.is_relative_to(root)
                and (os.name != 'nt' or executable.suffix.lower() == '.exe')):
            return str(executable)
    raise GateFailure('A trusted system Git executable is unavailable.')


def tracked_paths(root):
    git = git_executable(root)
    top = captured_command(
        [git, '-c', 'core.fsmonitor=false', '-C', str(root), 'rev-parse', '--show-toplevel'],
        cwd=root,
    ).decode('utf-8').rstrip('\r\n')
    require(Path(top).resolve() == Path(root).resolve())
    data = captured_command(
        [git, '-c', 'core.fsmonitor=false', '-C', str(root),
         'ls-files', '-z', '--cached', '--stage'],
        cwd=root,
    )
    require(data.endswith(b'\0'))
    paths = {}
    for record in data[:-1].split(b'\0'):
        pieces = record.split(b'\t', 1)
        require(len(pieces) == 2)
        header = pieces[0].split()
        # Index modes also reject links on checkouts that materialize them as
        # ordinary text files (for example core.symlinks=false on Windows).
        require(len(header) == 3 and header[0] in {b'100644', b'100755'}
                and header[2] == b'0'
                and re.fullmatch(rb'(?:[0-9a-f]{40}|[0-9a-f]{64})', header[1]))
        path = pieces[1].decode('utf-8')
        require(path not in paths)
        paths[path] = header[1].decode('ascii')
    require(0 < len(paths) <= MAX_FILES)
    canonical = {}
    for path in paths:
        require(safe_relative(path))
        parts = path.split('/')
        require(not any(private_component(part) for part in parts))
        # Include ancestors: distinct files below Notes/ and notes/ would share
        # one directory on common filesystems even if leaf names differ.
        for length in range(1, len(parts) + 1):
            node = '/'.join(parts[:length])
            portable = unicodedata.normalize('NFC', node).casefold()
            require(canonical.get(portable, node) == node)
            canonical[portable] = node
        require(not any(part.casefold() in FORBIDDEN_DIRECTORIES
                        for part in parts[:-1]))
    return paths


def stage_tracked(root, destination, indexed):
    paths = set(indexed)
    parents = {parent.as_posix() for path in paths for parent in Path(path).parents
               if parent != Path('.')}
    allowed = paths | parents
    staged, total = set(), 0
    # Untracked directories (including .git/build/temp) are never descended.
    with walk_tree(root, max_entries=4096, path_filter=allowed.__contains__) as entries:
        for entry in entries:
            if entry.relative not in allowed:
                continue
            require(entry.error is None and not is_link(entry.info))
            if entry.relative in parents:
                require(stat.S_ISDIR(entry.info.st_mode))
                continue
            require(stat.S_ISREG(entry.info.st_mode))
            data = entry.read(min(MAX_FILE_BYTES, MAX_TOTAL_BYTES - total))
            total += len(data)
            require(len(data) <= MAX_FILE_BYTES and total <= MAX_TOTAL_BYTES)
            require('\0' not in data.decode('utf-8'))
            algorithm = 'sha1' if len(indexed[entry.relative]) == 40 else 'sha256'
            digest = hashlib.new(algorithm, usedforsecurity=False)
            digest.update(f'blob {len(data)}\0'.encode('ascii'))
            digest.update(data)
            if digest.hexdigest() != indexed[entry.relative]:
                raise UnstagedSource('Indexed source differs from the worktree.')
            target = destination / entry.relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            staged.add(entry.relative)
    require(staged == paths)
    return total


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result)
        result[key] = value
    return result


def parse_report(data, paths):
    report = json.loads(data.decode('utf-8'), object_pairs_hook=unique_pairs)
    require(isinstance(report, dict) and set(report) == {
        'version', 'generated_at', 'plugins_used', 'filters_used', 'results', 'submitted',
    } and report['version'] == '1.5.0')
    submitted = report['submitted']
    require(isinstance(submitted, list) and len(submitted) == len(paths)
            and all(isinstance(path, str) for path in submitted)
            and set(submitted) == paths)
    plugins, filters = report['plugins_used'], report['filters_used']
    require(isinstance(plugins, list) and isinstance(filters, list))
    require(all(isinstance(item, dict) and isinstance(item.get('name'), str) for item in plugins))
    expected_plugins = {name: {'name': name} for name in PLUGIN_NAMES}
    expected_plugins['Base64HighEntropyString']['limit'] = 4.5
    expected_plugins['HexHighEntropyString']['limit'] = 3.0
    expected_plugins['KeywordDetector']['keyword_exclude'] = ''
    require(len(plugins) == len(expected_plugins)
            and {item['name']: item for item in plugins} == expected_plugins)
    require(all(isinstance(item, dict) and set(item) == {'path'}
                and isinstance(item['path'], str) for item in filters))
    require(len(filters) == len(FILTER_NAMES)
            and {item['path'] for item in filters} == FILTER_NAMES)
    results = report['results']
    require(isinstance(results, dict))
    findings = 0
    for path, values in results.items():
        require(path in paths and isinstance(values, list) and values)
        for finding in values:
            require(isinstance(finding, dict) and finding.get('filename') == path
                    and isinstance(finding.get('type'), str)
                    and type(finding.get('line_number')) is int and finding['line_number'] > 0
                    and finding.get('is_verified') is False
                    and isinstance(finding.get('hashed_secret'), str))
            findings += 1
    return findings


def check_tracked(root):
    # Make -C and cwd refer to the same directory without resolving symlinks;
    # the filesystem reader must still reject a linked inspection root.
    root = Path(root).absolute()
    indexed = tracked_paths(root)
    paths = set(indexed)
    with private_tool_directory('skillguard-source-check-') as temporary:
        destination = Path(temporary)
        stage_tracked(root, destination, indexed)
        # The pinned scan_files/CLI creates a CPU-count-sized multiprocessing
        # pool. Its public scan_file API stays serial and uses identical rules.
        command = [sys.executable, '-I', '-c', SCANNER_RUNNER]
        report = captured_command(command, cwd=destination)
        return len(paths), parse_report(report, paths)


class RedactedParser(argparse.ArgumentParser):
    def error(self, message):
        raise GateFailure('Invalid security-check arguments.')


def main(argv=None):
    try:
        parser = RedactedParser(prog='security-checks', description=__doc__)
        parser.add_argument('--root', type=Path, default=ROOT)
        args = parser.parse_args(argv)
        files, findings = check_tracked(args.root)
        if findings:
            print(f'Tracked-source scan blocked: {findings} potential secret finding(s). Details withheld.')
            return 1
        print(f'Tracked-source scan passed: {files} text files; no detected secrets. Verification disabled.')
        return 0
    except UnstagedSource:
        print('Tracked-source check failed: stage the exact source bytes first; path details withheld.', file=sys.stderr)
        return 2
    except (OSError, ValueError, RuntimeError, RecursionError, TypeError, KeyError,
            subprocess.SubprocessError):
        print('Tracked-source security check failed; scanner and path details withheld.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
