import contextlib
import io
import json
import os
from pathlib import Path, PureWindowsPath
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import security_checks as checks
from scripts import tool_environment as environments
from scripts import verify_distribution as verifier


class ToolEnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='skillguard-env-fixture-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()

    def test_real_child_does_not_receive_unknown_keys_or_credential_channels(self):
        blocked = [
            'OPENAI_API_KEY', 'GITHUB_TOKEN', 'UNRECOGNIZED_FUTURE_SETTING',
            'AWS_SHARED_CREDENTIALS_FILE', 'SSH_AUTH_SOCK', 'GPG_AGENT_INFO',
            'HTTPS_PROXY', 'https_proxy', 'HTTP_PROXY', 'ALL_PROXY',
            'PIP_INDEX_URL', 'PIP_EXTRA_INDEX_URL', 'PIP_CERT',
            'PYTHONPATH', 'PYTHONHOME', 'SSL_CERT_FILE',
            'GIT_CONFIG_COUNT', 'GIT_ASKPASS', 'VIRTUAL_ENV',
        ]
        marker = 'synthetic-environment-fixture'
        supplied = dict.fromkeys(blocked, marker)
        supplied.update(HOME=str(self.root), USERPROFILE=str(self.root),
                        PATH=str(self.root), TMPDIR=str(self.root),
                        TEMP=str(self.root), TMP=str(self.root),
                        APPDATA=str(self.root), LOCALAPPDATA=str(self.root),
                        XDG_CONFIG_HOME=str(self.root), NETRC=str(self.root / 'config'))
        supplied.update({name: str(self.root) for name in
                         ('ProgramFiles', 'ProgramFiles(x86)', 'ProgramW6432')})
        # These are inert fixture files, not real account configuration.
        for name in ('.netrc', '.gitconfig', 'pip.conf', 'config'):
            (self.root / name).write_text(marker, encoding='utf-8')
        code = (
            'import json, netrc, os; from pathlib import Path; '
            f'blocked = {blocked!r}; '
            'home = Path.home(); '
            'print(json.dumps({"unexpected": [key for key in blocked if key in os.environ], '
            '"home_has_config": any((home / name).exists() for name in '
            '(".netrc", ".gitconfig", "pip.conf")), '
            '"netrc_empty": netrc.netrc(os.environ["NETRC"]).hosts == {}}))'
        )
        # Load the helper for the first time in a fresh process. In particular,
        # this cannot pass merely because Windows cached a known-folder path
        # before the synthetic HOME/LOCALAPPDATA overrides were installed.
        program = f'''
import importlib.util, json, os, subprocess, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location('reviewed_environment', {str(Path(environments.__file__).resolve())!r})
helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)
before = dict(os.environ)
fixture = Path({str(self.root)!r})
git_candidates_clean = all(not candidate.resolve().is_relative_to(fixture)
                           for candidate in helper.trusted_git_candidates())
with helper.isolated_tool_environment() as environment:
    root = Path(environment['HOME']).parent
    outside_fixture = not root.is_relative_to(fixture)
    path_clean = str(fixture) not in environment['PATH'].split(os.pathsep)
    result = subprocess.run([sys.executable, '-I', '-c', {code!r}],
                            cwd=fixture, env=environment, capture_output=True, timeout=10)
    child = json.loads(result.stdout)
    child_ok = result.returncode == 0 and result.stderr == b''
print(json.dumps({{'child': child, 'child_ok': child_ok,
                  'outside_fixture': outside_fixture, 'path_clean': path_clean,
                  'git_candidates_clean': git_candidates_clean,
                  'cleaned': not root.exists(), 'parent_unchanged': dict(os.environ) == before}}))
'''
        bootstrap = environments._windows_bootstrap()[0] if os.name == 'nt' else {}
        result = subprocess.run(
            [sys.executable, '-I', '-c', program], cwd=self.root,
            env={**bootstrap, **supplied}, capture_output=True, timeout=20,
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, b'')
        self.assertEqual(json.loads(result.stdout), {
            'child': {'unexpected': [], 'home_has_config': False, 'netrc_empty': True},
            'child_ok': True, 'outside_fixture': True, 'path_clean': True,
            'git_candidates_clean': True, 'cleaned': True, 'parent_unchanged': True,
        })

    def test_home_config_cache_and_temp_are_fresh_and_cleaned(self):
        previous = None
        for _ in range(2):
            with environments.isolated_tool_environment() as environment:
                root = Path(environment['HOME']).parent
                self.assertNotEqual(root, previous)
                for name in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA',
                             'XDG_CONFIG_HOME', 'XDG_CONFIG_DIRS', 'XDG_CACHE_HOME',
                             'XDG_DATA_HOME', 'XDG_DATA_DIRS', 'XDG_STATE_HOME',
                             'XDG_RUNTIME_DIR', 'TMPDIR', 'TEMP', 'TMP'):
                    path = Path(environment[name])
                    self.assertTrue(path.is_dir())
                    self.assertTrue(path.is_relative_to(root))
                    self.assertEqual(list(path.iterdir()), [])
                self.assertEqual(Path(environment['NETRC']).read_bytes(), b'')
                self.assertEqual(Path(environment['GIT_CONFIG_GLOBAL']).read_bytes(), b'')
                if os.name != 'nt':
                    self.assertEqual(stat.S_IMODE(root.stat().st_mode), 0o700)
                (Path(environment['HOME']) / '.netrc').write_text('inert previous-run fixture')
            self.assertFalse(root.exists())
            previous = root

    def test_cached_or_caller_temp_directory_is_not_used(self):
        with patch.object(tempfile, 'tempdir', str(self.root)), \
                patch.dict(os.environ, {'TMPDIR': str(self.root), 'TEMP': str(self.root),
                                        'TMP': str(self.root)}):
            with environments.isolated_tool_environment() as environment:
                self.assertFalse(Path(environment['HOME']).is_relative_to(self.root))
                self.assertFalse(Path(environment['TMP']).is_relative_to(self.root))

    def test_environment_cleanup_runs_on_caller_failure(self):
        with self.assertRaisesRegex(RuntimeError, 'synthetic caller failure'):
            with environments.isolated_tool_environment() as environment:
                root = Path(environment['HOME']).parent
                raise RuntimeError('synthetic caller failure')
        self.assertFalse(root.exists())

    def test_environment_setup_failure_does_not_disclose_paths(self):
        marker = 'synthetic-private-path-marker'
        with patch.object(environments, '_temp_base', side_effect=OSError(marker)):
            with self.assertRaises(environments.ToolEnvironmentError) as error:
                with environments.isolated_tool_environment():
                    self.fail('An unsafe environment must not be yielded.')
        self.assertNotIn(marker, str(error.exception))
        for prefix in ('', 'a' * 65, '../outside', 'a/b', 'Uppercase', '\u00e9', 'a\n', None):
            with self.subTest(prefix=prefix), \
                    patch.object(environments, '_temp_base',
                                 side_effect=AssertionError('Invalid prefix reached storage')):
                with self.assertRaises(environments.ToolEnvironmentError):
                    with environments.private_tool_directory(prefix):
                        self.fail('An invalid prefix must not create a directory.')
        for prefix in ('a', 'a' * 64, 'task-0129'):
            with self.subTest(prefix=prefix), environments.private_tool_directory(prefix) as directory:
                self.assertTrue(directory.is_dir())
            self.assertFalse(directory.exists())

    def test_windows_bootstrap_uses_native_paths_not_environment(self):
        root = PureWindowsPath(r'C:\Windows')
        with patch.object(environments, '_windows_directory', return_value=root), \
                patch.dict(os.environ, {'SystemRoot': 'synthetic-override',
                                        'ComSpec': 'synthetic-override'}):
            bootstrap, paths = environments._windows_bootstrap()
        self.assertEqual(bootstrap['SystemRoot'], str(root))
        self.assertEqual(bootstrap['WINDIR'], str(root))
        self.assertEqual(bootstrap['SystemDrive'], 'C:')
        self.assertEqual(bootstrap['ComSpec'], str(root / 'System32' / 'cmd.exe'))
        self.assertEqual(paths, [str(root / 'System32'), str(root)])
        for value in ('relative', r'\\server\share', 'C:\\Windows;injected', 'C:\\Win\nows'):
            with self.subTest(value=value), self.assertRaises(environments.ToolEnvironmentError):
                environments._windows_path(value)

    def test_native_profile_query_is_bounded_and_closes_every_opened_token(self):
        import ctypes
        from ctypes import wintypes
        from types import SimpleNamespace
        from unittest.mock import Mock

        for failure in (None, 'open', 'query', 'size', 'path', 'close'):
            with self.subTest(failure=failure):
                opened, queried, closed = [], [], []
                def open_token(process, access, output):
                    self.assertEqual(access, 0x0008)
                    if failure == 'open':
                        return 0
                    ctypes.cast(output, ctypes.POINTER(wintypes.HANDLE)).contents.value = 777
                    opened.append(True)
                    return 1
                def profile(token, buffer, length):
                    self.assertEqual(token.value, 777)
                    size = ctypes.cast(length, ctypes.POINTER(wintypes.DWORD)).contents
                    self.assertEqual(size.value, 32768)
                    self.assertEqual(len(buffer), 32768)
                    queried.append(True)
                    if failure == 'query':
                        return 0
                    buffer.value = (r'\\server\synthetic-profile' if failure == 'path'
                                    else r'C:\SyntheticProfile')
                    size.value = 32769 if failure == 'size' else len(buffer.value) + 1
                    return 1
                def close(token):
                    self.assertEqual(token.value, 777)
                    closed.append(True)
                    return int(failure != 'close')
                libraries = {
                    'kernel32.dll': SimpleNamespace(GetCurrentProcess=Mock(return_value=111),
                                                   CloseHandle=Mock(side_effect=close)),
                    'advapi32.dll': SimpleNamespace(OpenProcessToken=Mock(side_effect=open_token)),
                    'userenv.dll': SimpleNamespace(GetUserProfileDirectoryW=Mock(side_effect=profile)),
                }
                def library(name, **options):
                    self.assertEqual(options, {'use_last_error': True, 'winmode': 0x00000800})
                    return libraries[name]
                with patch.object(ctypes, 'WinDLL', library, create=True), \
                        patch.dict(os.environ, {'USERPROFILE': 'synthetic-caller-override',
                                                'LOCALAPPDATA': 'synthetic-caller-override'}, clear=True):
                    if failure is None:
                        self.assertEqual(environments._windows_profile_directory(),
                                         PureWindowsPath(r'C:\SyntheticProfile'))
                    else:
                        with self.assertRaises(environments.ToolEnvironmentError) as error:
                            environments._windows_profile_directory()
                        self.assertNotIn('synthetic-caller-override', str(error.exception))
                self.assertEqual(len(queried), 0 if failure == 'open' else 1)
                self.assertEqual(len(closed), len(opened))

    def test_validation_error_does_not_echo_child_command_or_streams(self):
        marker = 'synthetic-command-and-output-marker'
        code = f'import sys; print({marker!r}); print({marker!r}, file=sys.stderr); sys.exit(7)'
        with self.assertRaises(RuntimeError) as error:
            verifier.run([sys.executable, '-I', '-c', code], self.root)
        self.assertNotIn(marker, str(error.exception))
        self.assertNotIn(code, str(error.exception))

    def test_verifier_cli_redacts_invalid_arguments_and_output_path_failures(self):
        marker = 'synthetic-private-cli-marker'
        destination = self.root / marker
        destination.mkdir()
        arguments = [
            ['--unrecognized-' + marker],
            ['--audit-locks', str(verifier.ROOT / 'requirements-build.txt'),
             '--audit-output', str(destination)],
        ]
        for values in arguments:
            with self.subTest(arguments=values), environments.isolated_tool_environment() as environment:
                result = subprocess.run(
                    [sys.executable, '-I', str(Path(verifier.__file__).resolve()), *values],
                    cwd=self.root, env=environment, capture_output=True, timeout=10,
                )
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, b'')
            self.assertNotIn(marker.encode(), result.stderr)
            self.assertNotIn(b'Traceback', result.stderr)
            self.assertIn(b'Distribution verification failed', result.stderr)

    def test_source_snapshot_ignores_caller_temp_directory(self):
        captured = []
        def stop_before_copy(root, destination, indexed):
            captured.append(destination)
            self.assertTrue(destination.is_dir())
            self.assertFalse(destination.is_relative_to(self.root))
            raise ValueError('synthetic stop before copying')
        with patch.object(tempfile, 'tempdir', str(self.root)), \
                patch.dict(os.environ, {'TMPDIR': str(self.root), 'TEMP': str(self.root)}), \
                patch.object(checks, 'tracked_paths', return_value={'fixture': '0' * 40}), \
                patch.object(checks, 'stage_tracked', stop_before_copy):
            with self.assertRaisesRegex(ValueError, 'synthetic stop before copying'):
                checks.check_tracked(self.root)
        self.assertEqual(len(captured), 1)
        self.assertFalse(captured[0].exists())

    def test_venv_bootstrap_runs_as_clean_absolute_python_child(self):
        captured = []
        def stop_after_bootstrap(command, cwd, expected=0):
            captured.append((command, cwd))
            raise RuntimeError('synthetic stop after bootstrap')
        with patch.object(verifier, 'project_config', return_value={}), \
                patch.object(verifier, 'locked_requirements', return_value=[]), \
                patch.object(tempfile, 'tempdir', str(self.root)), \
                patch.dict(os.environ, {'TMPDIR': str(self.root), 'TEMP': str(self.root)}), \
                patch.object(verifier, 'run', stop_after_bootstrap):
            with self.assertRaisesRegex(RuntimeError, 'synthetic stop after bootstrap'):
                verifier.smoke_test(self.root / 'fixture.whl', '0' * 64,
                                    self.root / 'report.txt', self.root)
        command, work = captured[0]
        self.assertEqual(command[:4], [sys.executable, '-I', '-m', 'venv'])
        self.assertTrue(Path(command[0]).is_absolute())
        self.assertFalse(work.is_relative_to(self.root))
        self.assertFalse(work.exists())


class FixedTaskLauncherTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='skillguard-task-fixture-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()

    def test_cli_requires_isolated_no_site_startup_and_redacts_extra_arguments(self):
        marker = 'synthetic-private-task-marker'
        for flags in (['-I'], ['-S'], ['-I', '-S']):
            with self.subTest(flags=flags), environments.isolated_tool_environment() as environment:
                result = subprocess.run(
                    [sys.executable, *flags, str(Path(environments.__file__).resolve()),
                     'tests', '--unknown-' + marker], cwd=self.root, env=environment,
                    capture_output=True, timeout=10,
                )
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, b'')
            self.assertNotIn(marker.encode(), result.stderr)
            self.assertNotIn(b'Traceback', result.stderr)

    def test_only_enumerated_tasks_are_accepted(self):
        marker = 'synthetic-unapproved-command'
        for arguments in ([marker], ['tests', marker], ['tests', '--root', str(self.root)]):
            output, errors = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors), \
                    patch.object(environments, 'run_task') as dispatch:
                self.assertEqual(environments.main(arguments), 2)
            dispatch.assert_not_called()
            self.assertNotIn(marker, output.getvalue() + errors.getvalue())

    def test_setup_has_only_fixed_hash_locked_download_and_offline_install(self):
        commands = []
        def capture(command, timeout=600):
            commands.append([str(value) for value in command])
            return 0, b'synthetic child details are not public output'
        with patch.object(environments, 'ROOT', self.root), \
                patch.object(environments, '_capture', capture):
            self.assertEqual(environments.run_task('setup'), (0, {'status': 'passed'}))
        self.assertEqual(len(commands), 2)
        for command in commands:
            self.assertEqual(command[:4], [sys.executable, '-I', '-m', 'pip'])
            self.assertIn('--require-hashes', command)
            self.assertIn('--only-binary=:all:', command)
            self.assertIn(str(self.root / 'requirements-build.txt'), command)
            self.assertIn(str(self.root / 'requirements-runtime.txt'), command)
        self.assertIn('download', commands[0])
        self.assertIn('--no-index', commands[1])

    def test_install_regenerates_private_requirement_instead_of_trusting_old_marker(self):
        stale = self.root / 'dist/verified-wheel.txt'
        stale.parent.mkdir()
        stale.write_text('untrusted stale marker', encoding='utf-8')
        requirement, commands = [], []
        def capture(command, timeout=600):
            command = [str(value) for value in command]
            commands.append(command)
            if '--wheel-requirements-output' in command:
                path = Path(command[command.index('--wheel-requirements-output') + 1])
                self.assertNotEqual(path, stale)
                self.assertTrue(path.parent.is_dir())
                path.write_text('synthetic freshly verified requirement', encoding='utf-8')
                requirement.append(path)
            else:
                self.assertEqual(Path(command[command.index('-r') + 1]), requirement[0])
                self.assertTrue(requirement[0].is_file())
                for flag in ('--no-index', '--no-deps', '--require-hashes',
                             '--force-reinstall', '--require-virtualenv'):
                    self.assertIn(flag, command)
            return 0, b''
        with patch.object(environments, 'ROOT', self.root), \
                patch.object(environments, '_capture', capture):
            self.assertEqual(environments.run_task('install'), (0, {'status': 'passed'}))
        self.assertEqual(len(commands), 2)
        self.assertFalse(requirement[0].exists())
        self.assertEqual(stale.read_text(encoding='utf-8'), 'untrusted stale marker')

    def test_audit_reports_require_every_exact_pin_and_consistent_exit_status(self):
        expected = {('fixture-package', '1.0')}
        clean = {'dependencies': [{'name': 'fixture-package', 'version': '1.0', 'vulns': []}], 'fixes': []}
        self.assertEqual(environments._audit_summary(0, json.dumps(clean).encode(), expected),
                         {'packages': 1, 'vulnerabilities': 0, 'status': 'passed'})
        finding = json.loads(json.dumps(clean))
        finding['dependencies'][0]['vulns'] = [{'id': 'CVE-2099-0001', 'fix_versions': ['1.1']}]
        self.assertEqual(environments._audit_summary(1, json.dumps(finding).encode(), expected)['vulnerabilities'], 1)
        cases = [(0, {'dependencies': [], 'fixes': []}),
                 (0, {'dependencies': clean['dependencies'] * 2, 'fixes': []}),
                 (0, {'dependencies': [{'name': 'fixture-package', 'skip_reason': 'synthetic'}], 'fixes': []}),
                 (0, {'dependencies': [{'name': 'fixture-package', 'version': '2.0', 'vulns': []}], 'fixes': []}),
                 (0, finding), (1, clean)]
        for status, report in cases:
            with self.subTest(status=status, report=report), self.assertRaises(environments.ToolEnvironmentError):
                environments._audit_summary(status, json.dumps(report).encode(), expected)

    def test_test_reports_reject_empty_false_success_and_unreviewed_skip_details(self):
        clean = {'tests_run': 1, 'failures': [], 'errors': [], 'skips': [],
                 'expected_failures': [], 'unexpected_successes': []}
        self.assertEqual(environments._test_summary(0, json.dumps(clean).encode())[1]['passed'], 1)
        for changes in (
            {'tests_run': 0}, {'failures': ['test_fixture.Case.test_failure']},
            {'skips': [{'test': 'test_fixture.Case.test_skip', 'reason': 'synthetic-private-reason'}]},
            {'skips': [{'test': 'test_fixture.Case.test_skip (private=value)', 'reason': 'Windows job assignment only'}]},
        ):
            with self.subTest(changes=changes), self.assertRaises(environments.ToolEnvironmentError):
                environments._test_summary(0, json.dumps({**clean, **changes}).encode())
        hardlinks = {**clean, 'skips': [{'test': 'test_fixture.Case.test_links', 'reason': 'Hard links unavailable'}]}
        self.assertEqual(environments._test_summary(0, json.dumps(hardlinks).encode())[0], 1)
        synthetic = 'gh' + 'p_' + 'X' * 36
        token_name = {**clean, 'failures': ['test_fixture.Case.test_' + synthetic]}
        with self.assertRaises(environments.ToolEnvironmentError) as error:
            environments._test_summary(1, json.dumps(token_name).encode())
        self.assertNotIn(synthetic, str(error.exception))
        with self.assertRaises(environments.ToolEnvironmentError):
            environments._json_report(b'{"value":1,"value":2}')

    def test_real_test_runner_reports_safe_names_without_subtest_values_or_tracebacks(self):
        folder = self.root / 'tests'
        folder.mkdir()
        marker = 'synthetic-private-subtest-marker'
        fixture = f'''import unittest
class Fixture(unittest.TestCase):
    def test_failure(self):
        with self.subTest(private={marker!r}):
            self.assertTrue(False, {marker!r})
    def test_output(self):
        print({marker!r})
    @unittest.skip('Windows job assignment only')
    def test_skip(self):
        pass
'''
        (folder / 'test_fixture.py').write_text(fixture, encoding='utf-8')
        status, data = environments._capture(
            environments._python('-c', environments.TEST_RUNNER, self.root), timeout=20)
        self.assertEqual(status, 1)
        self.assertNotIn(marker.encode(), data)
        self.assertNotIn(b'Traceback', data)
        status, report = environments._test_summary(status, data)
        self.assertEqual(status, 1)
        self.assertEqual(report['tests_run'], 3)
        self.assertEqual(report['passed'], 1)
        self.assertEqual(report['failures'], ['test_fixture.Fixture.test_failure'])
        self.assertEqual(report['skips'], [{'test': 'test_fixture.Fixture.test_skip',
                                           'reason': 'Windows job assignment only'}])

    def test_source_check_requires_its_exact_counted_success_record(self):
        output = b'Tracked-source scan passed: 37 text files; no detected secrets. Verification disabled.\n'
        with patch.object(environments, '_capture', return_value=(0, output)):
            self.assertEqual(environments.run_task('source-check'),
                             (0, {'status': 'passed', 'files': 37, 'findings': 0}))
        for status, data in ((0, b''), (0, output.replace(b'37', b'0')), (1, output),
                             (0, output + b'synthetic extra diagnostic')):
            with self.subTest(status=status), \
                    patch.object(environments, '_capture', return_value=(status, data)), \
                    self.assertRaises(environments.ToolEnvironmentError):
                environments.run_task('source-check')

    def test_windows_probe_reports_only_fixed_phase_booleans_and_fails_closed(self):
        compile(environments.WINDOWS_PROBE, '<fixed-windows-probe>', 'exec')
        fields = ('st_mode', 'st_dev', 'st_ino', 'st_nlink', 'st_size', 'st_mtime_ns',
                  'st_ctime_ns', 'st_birthtime_ns', 'st_file_attributes')
        phases = ('packaging_available', 'build_available', 'native_temp_base_exists',
                  'native_temp_base_outside_clean_home', 'private_workdir_created',
                  'nested_runner_succeeded')
        report = {'path': dict.fromkeys(fields, 1), 'handle': dict.fromkeys(fields, 1),
                  'reader_passed': True, 'phases': dict.fromkeys(phases, True)}
        report['handle']['st_ctime_ns'] = 2
        status, summary = environments._windows_probe_summary(report)
        self.assertEqual(status, 0)
        self.assertEqual(summary['differing_fields'], ['st_ctime_ns'])
        for name in phases:
            failed = {**report, 'phases': {**report['phases'], name: False}}
            status, summary = environments._windows_probe_summary(failed)
            self.assertEqual(status, 1)
            self.assertFalse(summary['phases'][name])
            self.assertEqual(summary['status'], 'failed')
        marker = 'synthetic-private-native-detail'
        invalid = [
            {**report, 'reader_passed': 1},
            {**report, 'phases': {**report['phases'], 'packaging_available': marker}},
            {**report, 'phases': {**report['phases'], marker: True}},
            {**report, 'path': {**report['path'], 'st_ino': marker}},
        ]
        for value in invalid:
            with self.assertRaises(environments.ToolEnvironmentError) as error:
                environments._windows_probe_summary(value)
            self.assertNotIn(marker, str(error.exception))


if __name__ == '__main__':
    unittest.main()
