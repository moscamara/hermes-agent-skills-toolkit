import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import random
import shutil
import string
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts import security_checks as checks


def clean_report():
    plugins = {name: {'name': name} for name in checks.PLUGIN_NAMES}
    plugins['Base64HighEntropyString']['limit'] = 4.5
    plugins['HexHighEntropyString']['limit'] = 3.0
    plugins['KeywordDetector']['keyword_exclude'] = ''
    return {
        'version': '1.5.0', 'generated_at': '2026-12-14T00:00:00Z',
        'plugins_used': list(plugins.values()),
        'filters_used': [{'path': name} for name in checks.FILTER_NAMES],
        'results': {}, 'submitted': ['review.py'],
    }


class SecurityChecksTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='source-gate-test-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / 'repo'
        self.root.mkdir()
        self.file = self.root / 'review.py'
        self.file.write_text('print("review")\n', encoding='utf-8')
        generator = random.Random(7)
        self.synthetic = 'gh' + 'p_' + ''.join(
            generator.choice(string.ascii_letters + string.digits) for _ in range(36))

    def run_gate(self, scanner_output=None, paths=None, root_argument=None):
        paths = paths if paths is not None else [self.file.name]
        calls = []
        def command(arguments, cwd):
            calls.append(arguments)
            if arguments[0] == 'trusted-git':
                self.assertTrue(Path(cwd).is_absolute())
                self.assertEqual(Path(cwd).resolve(), self.root.resolve())
                self.assertEqual(arguments[arguments.index('-C') + 1], str(cwd))
                if arguments[-1] == '--show-toplevel':
                    return str(self.root.resolve()).encode() + b'\n'
                content = self.file.read_bytes()
                digest = hashlib.sha1(f'blob {len(content)}\0'.encode() + content,
                                      usedforsecurity=False).hexdigest().encode()
                return b''.join(b'100644 ' + digest + b' 0\t' + path.encode('utf-8') + b'\0' for path in paths)
            self.assertNotEqual(Path(cwd), self.root)
            self.assertEqual(arguments[:3], [checks.sys.executable, '-I', '-c'])
            self.assertIn('is_ignored_due_to_verification_policies', arguments[3])
            self.assertIn('detect_secrets.filters.allowlist.is_line_allowlisted', arguments[3])
            self.assertIn('secrets.scan_file(', arguments[3])
            self.assertNotIn('scan_files(', arguments[3])
            self.assertEqual({path.relative_to(cwd).as_posix() for path in Path(cwd).rglob('*') if path.is_file()}, set(paths))
            return json.dumps(clean_report()).encode() if scanner_output is None else scanner_output
        output, errors = io.StringIO(), io.StringIO()
        with patch.object(checks, 'captured_command', command), patch.object(checks, 'git_executable', return_value='trusted-git'):
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                result = checks.main(['--root', str(self.root) if root_argument is None else root_argument])
        return result, output.getvalue() + errors.getvalue(), calls

    def test_clean_fixture_stages_only_tracked_source(self):
        (self.root / 'dist').mkdir()
        (self.root / 'dist' / 'untracked.txt').write_text(self.synthetic)
        (self.root / '.git').mkdir()
        (self.root / '.git' / 'untracked.txt').write_text(self.synthetic)
        (self.root / 'untracked.txt').write_text(self.synthetic)
        result, output, calls = self.run_gate()
        self.assertEqual(result, 0)
        self.assertIn('1 text files', output)
        self.assertEqual(len(calls), 3)

    def test_relative_root_is_not_repeated_in_git_directory_argument(self):
        with contextlib.chdir(self.root.parent):
            result, output, _ = self.run_gate(root_argument=self.root.name)
        self.assertEqual(result, 0)
        self.assertIn('1 text files', output)
        # macOS temporary paths can use /var while getcwd() returns /private/var.
        # Reproduce that trusted-ancestor alias without resolving the scan root.
        alias = self.root.parent / 'temporary-alias'
        try:
            alias.symlink_to(self.root.parent, target_is_directory=True)
        except OSError:
            return
        self.root = alias / self.root.name
        with contextlib.chdir(alias):
            self.assertEqual(self.run_gate(root_argument=self.root.name)[0], 0)

    def test_findings_block_even_when_scanner_exit_is_zero(self):
        self.file.write_text(self.synthetic + ' # pragma: allowlist secret\n')
        report = clean_report()
        report['results'] = {self.file.name: [{
            'filename': self.file.name, 'type': 'GitHub Token', 'line_number': 1,
            'is_verified': False, 'hashed_secret': '0' * 40,
            'unexpected_sensitive_text': self.synthetic,
        }]}
        result, output, calls = self.run_gate(json.dumps(report).encode())
        self.assertEqual(result, 1)
        self.assertNotIn(self.synthetic, output)
        self.assertNotIn(self.file.name, output)
        self.assertNotIn('--baseline', calls[-1])
        self.assertNotIn('--exclude-files', calls[-1])
        self.assertNotIn('--disable-plugin', calls[-1])

    def test_token_in_filename_is_rejected_without_echo(self):
        name = 'backup_' + self.synthetic + '.py'
        (self.root / name).write_text('harmless\n')
        result, output, calls = self.run_gate(paths=[name])
        self.assertEqual(result, 2)
        self.assertNotIn(name, output)
        self.assertNotIn(self.synthetic, output)
        self.assertEqual(len(calls), 2)

    def test_malformed_or_weakened_scanner_reports_fail_closed(self):
        cases = [b'not json', b'{}', b'{"results":{},"results":{}}']
        for field, value in [('version', 'unknown'), ('results', []), ('plugins_used', []), ('filters_used', [])]:
            report = clean_report()
            report[field] = value
            cases.append(json.dumps(report).encode())
        report = clean_report()
        report['results'] = {self.synthetic: []}
        cases.append(json.dumps(report).encode())
        for data in cases:
            with self.subTest(case=data[:20]):
                result, output, _ = self.run_gate(data)
                self.assertEqual(result, 2)
                self.assertNotIn(self.synthetic, output)

    def test_missing_binary_oversized_and_aggregate_limits(self):
        for value in [b'\xff', b'\x00']:
            self.file.write_bytes(value)
            self.assertEqual(self.run_gate()[0], 2)
        self.file.write_bytes(b'x' * 11)
        with patch.object(checks, 'MAX_FILE_BYTES', 10):
            self.assertEqual(self.run_gate()[0], 2)
        with patch.object(checks, 'MAX_TOTAL_BYTES', 10):
            self.assertEqual(self.run_gate()[0], 2)
        self.assertEqual(self.run_gate(paths=['missing.py'])[0], 2)
        with patch.object(checks, 'MAX_FILES', 0):
            self.assertEqual(self.run_gate()[0], 2)

    def test_unsafe_and_generated_tracked_paths_are_rejected(self):
        for path in ['../outside', '/outside', 'a\\b', 'a\nb', 'build/output.py', 'dist/package.txt', 'temp/file.py']:
            with self.subTest(path=path):
                result, output, _ = self.run_gate(paths=[path])
                self.assertEqual(result, 2)
                self.assertNotIn(path, output)

    def test_force_added_private_paths_reject_before_copy_without_echo(self):
        for name in ('.env', 'nested/.ENV.local', '.env.example.bak', 'conf/.netrc',
                     '.aws/credentials', '.ssh/config', '.hermes/config.yaml',
                     'demo/id_ed25519', 'nested/identity.P12', 'account.key', '.npmrc',
                     'service-account.json', 'vault.kdbx'):
            with self.subTest(name=name), patch.object(checks, 'stage_tracked') as stage:
                status, output, calls = self.run_gate(paths=[name])
                stage.assert_not_called()
                self.assertEqual((status, len(calls)), (2, 2))
                self.assertNotIn(name, output)
        sample = self.root / '.env.example'
        sample.write_bytes(self.file.read_bytes())
        report = clean_report()
        report['submitted'] = [sample.name]
        status, _, calls = self.run_gate(json.dumps(report).encode(), paths=[sample.name])
        self.assertEqual((status, len(calls)), (0, 3))

    def test_incomplete_or_substituted_scanner_inventory_is_rejected(self):
        (self.root / 'other.py').write_bytes(self.file.read_bytes())
        for submitted in ([], ['review.py'], ['review.py', 'review.py'],
                          ['review.py', 'unrelated.py'], ['review.py', None]):
            report = clean_report()
            report['submitted'] = submitted
            status, output, _ = self.run_gate(json.dumps(report).encode(),
                                              paths=['review.py', 'other.py'])
            self.assertEqual(status, 2)
            self.assertNotIn('unrelated.py', output)

    def test_tracked_links_and_linked_ancestors_are_rejected(self):
        outside = Path(self.temporary.name) / 'outside'
        outside.mkdir()
        (outside / 'data.py').write_text(self.synthetic)
        try:
            (self.root / 'linked.py').symlink_to(outside / 'data.py')
            (self.root / 'linked').symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest('Symlinks unavailable')
        for path in ['linked.py', 'linked/data.py']:
            result, output, _ = self.run_gate(paths=[path])
            self.assertEqual(result, 2)
            self.assertNotIn(self.synthetic, output)

    def test_hardlinks_and_special_files_are_rejected(self):
        try:
            os.link(self.file, self.root / 'hardlink.py')
        except OSError:
            self.skipTest('Hard links unavailable')
        self.assertEqual(self.run_gate()[0], 2)
        if hasattr(os, 'mkfifo'):
            os.mkfifo(self.root / 'pipe')
            self.assertEqual(self.run_gate(paths=['pipe'])[0], 2)

    def test_index_links_submodules_conflicts_and_duplicates_are_rejected(self):
        for mode, stage in [(b'120000', b'0'), (b'160000', b'0'), (b'100644', b'1')]:
            index = mode + b' ' + b'0' * 40 + b' ' + stage + b'\treview.py\0'
            with patch.object(checks, 'captured_command', side_effect=[str(self.root).encode() + b'\n', index]), patch.object(checks, 'git_executable', return_value='trusted-git'):
                with self.assertRaises(checks.GateFailure):
                    checks.tracked_paths(self.root)
        self.assertEqual(self.run_gate(paths=['review.py', 'review.py'])[0], 2)

    def test_cross_platform_path_collisions_are_rejected_before_staging(self):
        for paths in [['notes.py', 'Notes.py'], ['caf\u00e9.py', 'cafe\u0301.py'],
                      ['notes/a.py', 'Notes/b.py'], ['caf\u00e9/a.py', 'cafe\u0301/b.py']]:
            with self.subTest(paths=paths):
                with patch.object(checks, 'stage_tracked', side_effect=AssertionError('Must reject before staging')):
                    result, output, calls = self.run_gate(paths=paths)
                self.assertEqual(result, 2)
                self.assertEqual(len(calls), 2)
                self.assertNotIn(paths[0], output)
                self.assertNotIn(paths[1], output)

    def test_exact_index_bytes_and_both_git_object_formats(self):
        content = self.file.read_bytes()
        for algorithm in ['sha1', 'sha256']:
            indexed = {self.file.name: hashlib.new(
                algorithm, f'blob {len(content)}\0'.encode() + content,
                usedforsecurity=False).hexdigest()}
            destination = Path(self.temporary.name) / algorithm
            destination.mkdir()
            checks.stage_tracked(self.root, destination, indexed)
            self.assertEqual((destination / self.file.name).read_bytes(), content)
            self.file.write_bytes(content + b'changed')
            with self.assertRaises(checks.UnstagedSource):
                checks.stage_tracked(self.root, destination, indexed)
            self.file.write_bytes(content)

    def test_git_root_and_environment_cannot_redirect_scope(self):
        with patch.object(checks, 'captured_command', return_value=b'/different-root\n'), patch.object(checks, 'git_executable', return_value='trusted-git'):
            with self.assertRaises(checks.GateFailure):
                checks.tracked_paths(self.root)
        homes = []
        inherited = {'GIT_INDEX_FILE': self.synthetic, 'GIT_WORK_TREE': self.synthetic,
                     'GIT_CONFIG_PARAMETERS': self.synthetic,
                     'PYTHONPATH': self.synthetic, 'PYTHONHOME': self.synthetic,
                     'GITHUB_TOKEN': self.synthetic, 'CUSTOM_PRIVATE_VALUE': self.synthetic,
                     'SSH_AUTH_SOCK': self.synthetic, 'HTTPS_PROXY': self.synthetic}
        def child(*args, env, **kwargs):
            for key in inherited:
                self.assertNotIn(key, env)
            self.assertNotIn(self.synthetic, repr(env))
            self.assertEqual(env['GIT_CONFIG_NOSYSTEM'], '1')
            self.assertEqual(env['GIT_TERMINAL_PROMPT'], '0')
            homes.append(Path(env['HOME']))
            self.assertTrue(homes[-1].is_dir())
            configuration = Path(env['GIT_CONFIG_GLOBAL'])
            self.assertTrue(configuration.is_relative_to(homes[-1].parent))
            self.assertEqual(configuration.read_bytes(), b'')
            self.assertEqual(kwargs['timeout'], checks.PROCESS_TIMEOUT)
            self.assertEqual(kwargs['max_output_bytes'], checks.MAX_OUTPUT_BYTES)
            return 0, b'fixture', b''
        with patch.dict(os.environ, inherited, clear=True):
            with patch.object(checks, 'run_bounded', child):
                self.assertEqual(checks.captured_command([checks.sys.executable], self.root), b'fixture')
        self.assertEqual(len(homes), 1)
        self.assertFalse(homes[0].exists())

    def test_git_resolution_ignores_caller_path_and_rejects_unsafe_candidates(self):
        name = 'git.exe' if os.name == 'nt' else 'git'
        trusted = Path(self.temporary.name) / 'trusted-bin'
        trusted.mkdir()
        for directory in [self.root, trusted]:
            executable = directory / name
            executable.write_bytes(b'fixture; never executed\n')
            executable.chmod(0o700)
        unsafe = [str(self.root / name), '', name, str(Path('relative') / name),
                  str(self.root / 'bin' / name)]
        with patch.object(checks, 'trusted_git_candidates', return_value=unsafe + [str(trusted / name)]), \
                patch.object(os, 'get_exec_path', side_effect=AssertionError('Caller PATH must not be used')):
            self.assertEqual(checks.git_executable(self.root), str((trusted / name).resolve()))
        with patch.object(checks, 'trusted_git_candidates', return_value=unsafe):
            with self.assertRaises(checks.GateFailure):
                checks.git_executable(self.root)
        try:
            alias = Path(self.temporary.name) / 'alias-bin'
            alias.symlink_to(self.root, target_is_directory=True)
        except OSError:
            return
        with patch.object(checks, 'trusted_git_candidates', return_value=[str(alias / name)]):
            with self.assertRaises(checks.GateFailure):
                checks.git_executable(self.root)

    def test_system_git_runs_with_isolated_configuration(self):
        # This invokes only the trusted system Git's version command. It also
        # exercises native Program Files lookup on Windows, without account or
        # repository access and without requiring detect-secrets installation.
        inherited = {'PATH': str(self.root), 'GIT_EXEC_PATH': str(self.root),
                     'GIT_CONFIG_GLOBAL': str(self.root / 'missing-config'),
                     'GIT_ASKPASS': self.synthetic, 'SSH_AUTH_SOCK': self.synthetic,
                     'ProgramFiles': str(self.root), 'ProgramFiles(x86)': str(self.root),
                     'ProgramW6432': str(self.root), 'SystemRoot': str(self.root),
                     'WINDIR': str(self.root)}
        with patch.dict(os.environ, inherited, clear=True):
            executable = checks.git_executable(self.root)
            self.assertTrue(Path(executable).is_absolute())
            self.assertFalse(Path(executable).is_relative_to(self.root))
            output = checks.captured_command([executable, '--version'], self.root)
        self.assertTrue(output.startswith(b'git version '))
        self.assertNotIn(self.synthetic.encode(), output)

    def test_process_failures_output_limits_and_timeouts_are_redacted(self):
        for result in [(1, self.synthetic.encode(), b''), (0, b'', self.synthetic.encode())]:
            with patch.object(checks, 'run_bounded', return_value=result):
                with self.assertRaises(checks.GateFailure):
                    checks.captured_command(['scanner'], self.root)
        with patch.object(checks, 'MAX_OUTPUT_BYTES', 10), patch.object(checks, 'run_bounded', return_value=(0, b'x' * 11, b'')):
            with self.assertRaises(checks.GateFailure):
                checks.captured_command(['scanner'], self.root)
        for failure in [FileNotFoundError(self.synthetic), subprocess.TimeoutExpired(self.synthetic, 1), ValueError(self.synthetic)]:
            with patch.object(checks, 'captured_command', side_effect=failure):
                output, errors = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                    self.assertEqual(checks.main(['--root', str(self.root)]), 2)
                self.assertNotIn(self.synthetic, output.getvalue() + errors.getvalue())

    def test_argument_errors_do_not_echo_inputs(self):
        output, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            self.assertEqual(checks.main(['--unknown', self.synthetic]), 2)
        self.assertNotIn(self.synthetic, output.getvalue() + errors.getvalue())

    def test_isolated_gate_does_not_import_root_or_script_shadow_modules(self):
        checkout = Path(self.temporary.name) / 'isolated-checkout'
        for relative in ['scripts/security_checks.py', 'scripts/process_limits.py',
                         'scripts/tool_environment.py',
                         'skillguard/policy.py', 'skillguard/filesystem.py']:
            target = checkout / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(checks.ROOT / relative, target)
        marker = Path(self.temporary.name) / 'unexpected-import.txt'
        marker_source = 'from pathlib import Path\nPath(' + repr(str(marker)) + ').write_text("unexpected")\n'
        for directory in [checkout, checkout / 'scripts']:
            for name in ['yaml.py', 'json.py', 'detect_secrets.py', 'sitecustomize.py']:
                (directory / name).write_text(marker_source, encoding='utf-8')
        environment = os.environ.copy()
        environment['PYTHONPATH'] = str(checkout)
        result = subprocess.run(
            [checks.sys.executable, '-I', str(checkout / 'scripts/security_checks.py'),
             '--unknown', self.synthetic], cwd=checkout, env=environment,
            capture_output=True, timeout=10,
        )
        self.assertEqual(result.returncode, 2)
        self.assertFalse(marker.exists())
        self.assertEqual(result.stdout, b'')
        self.assertIn(b'details withheld', result.stderr)
        self.assertNotIn(self.synthetic.encode(), result.stderr)
        # -S prevents startup sitecustomize, outside the script's control. The
        # script must then reject missing -I before importing local json.py.
        result = subprocess.run(
            [checks.sys.executable, '-S', str(checkout / 'scripts/security_checks.py')],
            cwd=checkout, env=environment, capture_output=True, timeout=10,
        )
        self.assertEqual(result.returncode, 2)
        self.assertFalse(marker.exists())
        self.assertIn(b'Use python -I', result.stderr)


if __name__ == '__main__':
    unittest.main()
