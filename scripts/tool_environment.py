"""Minimal environments for reviewed maintainer tools.

No caller environment variables are inherited. Home, configuration, cache and
temporary paths are fresh for each invocation, and executable search paths come
from the running trusted Python and fixed OS locations. This limits accidental
credential inheritance; it is not a filesystem, keychain or network sandbox.
The host, interpreter, system directories and invoked tools must still be trusted.
"""
import sys

if __name__ == '__main__' and (not sys.flags.isolated or not sys.flags.no_site):
    print('Use python -I -S scripts/tool_environment.py TASK.', file=sys.stderr)
    raise SystemExit(2)

import argparse
from contextlib import contextmanager
import importlib.util
import json
import os
from pathlib import Path, PureWindowsPath
import re
import tempfile


ROOT = Path(__file__).resolve().parents[1]
_PROCESS_SOURCE = Path(__file__).resolve().with_name('process_limits.py')
_POLICY_SOURCE = ROOT / 'skillguard/policy.py'
_bounded_runner = None
_identifier_policy = None
TASKS = ('setup', 'build', 'verify', 'install', 'tests', 'bundled-check',
         'audit-setup', 'audit', 'source-check', 'windows-probe', 'portable')
SKIP_REASONS = frozenset({
    'Descriptor-relative traversal unavailable', 'Directory symlinks unavailable',
    'FIFO unavailable', 'FIFOs unavailable',
    'Filesystem change-time resolution cannot distinguish rewrite',
    'Hard links unavailable', 'Linux descriptor accounting unavailable',
    'Open directory replacement unavailable on this platform',
    'POSIX metadata change-time semantics unavailable', 'Symlinks unavailable',
    'Windows job assignment only', 'directory symlinks unavailable',
    'filesystem aliases case variants', 'hard links unavailable', 'symlinks unavailable',
})
TEST_RUNNER = r'''
import contextlib, json, os, sys, unittest
from pathlib import Path
root = Path(sys.argv[1])
sys.path.insert(0, str(root))
def identifier(test):
    return getattr(test, 'test_case', test).id()
with open(os.devnull, 'w', encoding='utf-8') as quiet:
    with contextlib.redirect_stdout(quiet), contextlib.redirect_stderr(quiet):
        suite = unittest.defaultTestLoader.discover(str(root / 'tests'))
        result = unittest.TestResult()
        suite.run(result)
report = {
    'tests_run': result.testsRun,
    'failures': [identifier(test) for test, _ in result.failures],
    'errors': [identifier(test) for test, _ in result.errors],
    'skips': [{'test': identifier(test), 'reason': reason} for test, reason in result.skipped],
    'expected_failures': [identifier(test) for test, _ in result.expectedFailures],
    'unexpected_successes': [identifier(test) for test in result.unexpectedSuccesses],
}
print(json.dumps(report))
raise SystemExit(0 if result.wasSuccessful() else 1)
'''
BUNDLED_RUNNER = r'''
import runpy, sys
from pathlib import Path
root = Path(sys.argv[1])
sys.path.insert(0, str(root))
sys.argv = ['skillguard', 'check', str(root / 'skills'), '--strict']
runpy.run_module('skillguard', run_name='__main__')
'''
WINDOWS_PROBE = r'''
import contextlib, importlib, importlib.util, json, os, sys, time
from pathlib import Path
root, work = map(Path, sys.argv[1:])
def reviewed(name, directory):
    spec = importlib.util.spec_from_file_location('_native_probe_' + name, root / directory / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module
reader = reviewed('filesystem', 'skillguard')
helper = reviewed('tool_environment', 'scripts')
processes = reviewed('process_limits', 'scripts')
fields = ('st_mode', 'st_dev', 'st_ino', 'st_nlink', 'st_size', 'st_mtime_ns', 'st_ctime_ns', 'st_birthtime_ns', 'st_file_attributes')
report = {'path': dict.fromkeys(fields), 'handle': dict.fromkeys(fields)}
def attempt(operation):
    try:
        return bool(operation())
    except Exception:
        return False
def file_probe():
    path = work / 'fixture.txt'
    path.write_bytes(b'initial fixture')
    time.sleep(0.05)
    path.write_bytes(b'updated fixture')
    os.utime(path, ns=(1700000000000000000, 1700000000000000000))
    before = path.lstat()
    descriptor = os.open(path, os.O_RDONLY | getattr(os, 'O_BINARY', 0))
    try:
        opened = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    report['path'] = {name: getattr(before, name, None) for name in fields}
    report['handle'] = {name: getattr(opened, name, None) for name in fields}
    return reader.read_regular_file(path, 1024) == b'updated fixture'
def private_directory():
    with helper.private_tool_directory('skillguard-nested-probe-') as directory:
        return directory.is_dir()
def nested_process():
    # Isolate job nesting from temp-folder discovery. This minimal stdlib child
    # needs only native system bootstrap values, never caller credentials.
    environment, _ = helper._windows_bootstrap()
    environment.update(PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
    status, output, errors = processes.run_bounded(
        [sys.executable, '-I', '-S', '-c', 'print("nested-probe-ok")'],
        cwd=work, env=environment, timeout=15, max_output_bytes=1024)
    return status == 0 and output.strip() == b'nested-probe-ok' and not errors
with open(os.devnull, 'w', encoding='utf-8') as quiet:
    with contextlib.redirect_stdout(quiet), contextlib.redirect_stderr(quiet):
        report['reader_passed'] = attempt(file_probe)
        report['phases'] = {
            'packaging_available': attempt(lambda: importlib.import_module('packaging')),
            'build_available': attempt(lambda: importlib.import_module('build')),
            'native_temp_base_exists': attempt(lambda: helper._temp_base().is_dir()),
            'native_temp_base_outside_clean_home': attempt(
                lambda: not helper._temp_base().is_relative_to(Path(os.environ['HOME']).parent)),
            'private_workdir_created': attempt(private_directory),
            'nested_runner_succeeded': attempt(nested_process),
        }
print(json.dumps(report))
'''


class ToolEnvironmentError(RuntimeError):
    """Environment setup failed without disclosing paths or caller values."""


def _windows_path(value):
    path = PureWindowsPath(value)
    if (not path.is_absolute() or len(path.drive) != 2 or path.drive[1] != ':'
            or not path.drive[0].isalpha() or ';' in value
            or any(ord(character) < 32 or ord(character) == 127 for character in value)):
        raise ToolEnvironmentError('A trusted Windows system path is unavailable.')
    return path


def _windows_directory():
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL('kernel32.dll', use_last_error=True, winmode=0x00000800)
    query = kernel.GetWindowsDirectoryW
    query.argtypes = (wintypes.LPWSTR, wintypes.UINT)
    query.restype = wintypes.UINT
    buffer = ctypes.create_unicode_buffer(260)
    length = query(buffer, len(buffer))
    if not 0 < length < len(buffer):
        raise ToolEnvironmentError('A trusted Windows system path is unavailable.')
    return _windows_path(buffer.value)


def _windows_known_folder(identifier):
    # Use shell lookup only for system Program Files locations. User-folder
    # lookup proved unreliable under a replaced process environment; temporary
    # storage instead queries the current process token's native profile root.
    import ctypes
    from ctypes import wintypes

    shell = ctypes.WinDLL('shell32.dll', use_last_error=True, winmode=0x00000800)
    query = shell.SHGetFolderPathW
    query.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.HANDLE,
                      wintypes.DWORD, wintypes.LPWSTR)
    query.restype = ctypes.c_long
    buffer = ctypes.create_unicode_buffer(260)
    if query(None, identifier, None, 0, buffer) != 0:
        raise ToolEnvironmentError('A trusted Windows folder is unavailable.')
    return _windows_path(buffer.value)


def _windows_profile_directory():
    """Query the current user's profile through an explicit TOKEN_QUERY handle."""
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL('kernel32.dll', use_last_error=True, winmode=0x00000800)
    security = ctypes.WinDLL('advapi32.dll', use_last_error=True, winmode=0x00000800)
    userenv = ctypes.WinDLL('userenv.dll', use_last_error=True, winmode=0x00000800)
    kernel.GetCurrentProcess.argtypes = ()
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.CloseHandle.restype = wintypes.BOOL
    security.OpenProcessToken.argtypes = (wintypes.HANDLE, wintypes.DWORD,
                                         ctypes.POINTER(wintypes.HANDLE))
    security.OpenProcessToken.restype = wintypes.BOOL
    userenv.GetUserProfileDirectoryW.argtypes = (wintypes.HANDLE, wintypes.LPWSTR,
                                                ctypes.POINTER(wintypes.DWORD))
    userenv.GetUserProfileDirectoryW.restype = wintypes.BOOL
    token = wintypes.HANDLE()
    if not security.OpenProcessToken(kernel.GetCurrentProcess(), 0x0008,
                                     ctypes.byref(token)) or not token.value:
        raise ToolEnvironmentError('A native profile token is unavailable.')
    try:
        buffer = ctypes.create_unicode_buffer(32768)
        length = wintypes.DWORD(len(buffer))
        if (not userenv.GetUserProfileDirectoryW(token, buffer, ctypes.byref(length))
                or not 0 < length.value <= len(buffer)):
            raise ToolEnvironmentError('A native profile directory is unavailable.')
        return _windows_path(buffer.value)
    finally:
        if not kernel.CloseHandle(token):
            raise ToolEnvironmentError('Could not close a native profile token.')


def _windows_bootstrap():
    root = _windows_directory()
    system = root / 'System32'
    return {
        'SystemRoot': str(root), 'WINDIR': str(root), 'SystemDrive': root.drive,
        'ComSpec': str(system / 'cmd.exe'), 'PATHEXT': '.COM;.EXE;.BAT;.CMD',
    }, [str(system), str(root)]


def _temp_base():
    # Explicit dir= avoids both caller TMPDIR/TEMP/TMP and tempfile's cached
    # choice, which could otherwise redirect the new home into the checkout.
    path = (Path(str(_windows_profile_directory())) if os.name == 'nt'
            else Path('/tmp'))
    path = path.resolve(strict=True)
    if os.name == 'nt':
        _windows_path(str(path))
    if not path.is_dir():
        raise ToolEnvironmentError('A trusted temporary directory is unavailable.')
    return path


def trusted_git_candidates():
    """Support system Git locations only; never search the caller's PATH."""
    if os.name != 'nt':
        return (Path('/usr/bin/git'), Path('/bin/git'))
    folders = [_windows_known_folder(0x0026)]
    try:
        extra = _windows_known_folder(0x002a)
    except ToolEnvironmentError:
        extra = None
    if extra is not None and extra not in folders:
        folders.append(extra)
    return tuple(Path(str(folder / 'Git' / directory / 'git.exe'))
                 for folder in folders for directory in ('cmd', 'bin'))


def _search_path(system_paths):
    executable = Path(sys.executable)
    if not executable.is_absolute():
        raise ToolEnvironmentError('A trusted Python executable is unavailable.')
    paths = [str(executable.parent), *system_paths]
    if any(os.pathsep in path or any(ord(char) < 32 or ord(char) == 127 for char in path)
           for path in paths):
        raise ToolEnvironmentError('A trusted executable search path is unavailable.')
    return os.pathsep.join(dict.fromkeys(paths))


@contextmanager
def private_tool_directory(prefix='skillguard-work-'):
    """Create fresh work storage without consulting caller temp settings."""
    if not isinstance(prefix, str) or not re.fullmatch(r'[a-z0-9-]{1,64}', prefix):
        raise ToolEnvironmentError('Invalid private work directory prefix.')
    try:
        with tempfile.TemporaryDirectory(prefix=prefix, dir=_temp_base()) as temporary:
            yield Path(temporary)
    except OSError:
        raise ToolEnvironmentError('Could not prepare or clean a private work directory.') from None


@contextmanager
def isolated_tool_environment():
    """Yield a constructed allowlist environment until its child has exited."""
    try:
        with private_tool_directory('skillguard-tool-') as root:
            paths = {}
            for name in ('home', 'config', 'cache', 'data', 'state', 'runtime',
                         'temp', 'appdata', 'localappdata'):
                path = root / name
                path.mkdir(mode=0o700)
                paths[name] = str(path)
            empty = root / 'empty-config'
            empty.write_bytes(b'')
            empty.chmod(0o600)
            environment = {
                'HOME': paths['home'], 'USERPROFILE': paths['home'],
                'XDG_CONFIG_HOME': paths['config'], 'XDG_CONFIG_DIRS': paths['config'],
                'XDG_CACHE_HOME': paths['cache'], 'XDG_DATA_HOME': paths['data'],
                'XDG_DATA_DIRS': paths['data'], 'XDG_STATE_HOME': paths['state'],
                'XDG_RUNTIME_DIR': paths['runtime'], 'APPDATA': paths['appdata'],
                'LOCALAPPDATA': paths['localappdata'],
                'TMPDIR': paths['temp'], 'TEMP': paths['temp'], 'TMP': paths['temp'],
                'LANG': 'C', 'LC_ALL': 'C',
                'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8',
                'PYTHONNOUSERSITE': '1',
                'PIP_CONFIG_FILE': os.devnull, 'PIP_NO_INPUT': '1',
                'PIP_DISABLE_PIP_VERSION_CHECK': '1', 'PIP_NO_CACHE_DIR': '1',
                'PIP_CACHE_DIR': paths['cache'],
                'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_SYSTEM': str(empty),
                'GIT_CONFIG_GLOBAL': str(empty), 'GIT_TERMINAL_PROMPT': '0',
                'NETRC': str(empty),
            }
            if os.name == 'nt':
                bootstrap, system_paths = _windows_bootstrap()
                environment.update(bootstrap)
                home = PureWindowsPath(paths['home'])
                environment.update(HOMEDRIVE=home.drive,
                                   HOMEPATH=str(home)[len(home.drive):])
            else:
                system_paths = ['/usr/bin', '/bin']
            environment['PATH'] = _search_path(system_paths)
            yield environment
    except OSError:
        raise ToolEnvironmentError('Could not prepare or clean a tool environment.') from None


def _require(condition):
    if not condition:
        raise ToolEnvironmentError('Maintainer task could not be verified.')


def _capture(command, timeout=600):
    global _bounded_runner
    if _bounded_runner is None:
        spec = importlib.util.spec_from_file_location('_skillguard_launcher_process', _PROCESS_SOURCE)
        _require(spec is not None and spec.loader is not None)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        _bounded_runner = module.run_bounded
    with isolated_tool_environment() as environment:
        status, output, _ = _bounded_runner(
            [str(argument) for argument in command], cwd=ROOT, env=environment,
            timeout=timeout, max_output_bytes=4_000_000,
        )
    return status, output


def _checked(command, timeout=600):
    status, output = _capture(command, timeout)
    _require(status == 0)
    return output


def _python(*arguments):
    return [sys.executable, '-I', *arguments]


def _verifier(*arguments):
    return _python(ROOT / 'scripts/verify_distribution.py',
                   '--wheelhouse', ROOT / 'dist/dependency-wheels', *arguments)


def _json_report(data):
    _require(isinstance(data, bytes) and 0 < len(data) <= 4_000_000)
    def unique(pairs):
        result = {}
        for key, value in pairs:
            _require(key not in result)
            result[key] = value
        return result
    report = json.loads(data.decode('utf-8'), object_pairs_hook=unique)
    _require(isinstance(report, dict))
    return report


def _test_summary(status, data):
    report = _json_report(data)
    _require(set(report) == {'tests_run', 'failures', 'errors', 'skips',
                             'expected_failures', 'unexpected_successes'})
    count = report['tests_run']
    _require(type(count) is int and 0 < count <= 10_000)
    identifiers = []
    for key in ('failures', 'errors', 'expected_failures', 'unexpected_successes'):
        _require(isinstance(report[key], list) and len(report[key]) <= 10_000)
        identifiers.extend(report[key])
    _require(isinstance(report['skips'], list) and len(report['skips']) <= 10_000)
    for item in report['skips']:
        _require(isinstance(item, dict) and set(item) == {'test', 'reason'}
                 and item['reason'] in SKIP_REASONS)
        identifiers.append(item['test'])
    _require(all(_safe_test_identifier(value) for value in identifiers))
    _require(len(set(identifiers)) <= count)
    successful = not (report['failures'] or report['errors'] or report['unexpected_successes'])
    _require(status == (0 if successful else 1))
    missing_hardlinks = any(item['reason'].lower() == 'hard links unavailable'
                           for item in report['skips'])
    report.update(passed=count - len(set(identifiers)),
                  status='passed' if successful and not missing_hardlinks else 'failed',
                  required_capability_missing=missing_hardlinks)
    return (0 if successful and not missing_hardlinks else 1), report


def _safe_test_identifier(value):
    global _identifier_policy
    if not (isinstance(value, str) and len(value) <= 256
            and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*){1,6}', value)):
        return False
    if _identifier_policy is None:
        spec = importlib.util.spec_from_file_location('_skillguard_launcher_policy', _POLICY_SOURCE)
        _require(spec is not None and spec.loader is not None)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _identifier_policy = module.safe_relative
    return _identifier_policy(value)


def _requested_pins(path):
    with path.open('rb') as stream:
        data = stream.read(2_000_001)
    _require(len(data) <= 2_000_000)
    pins = set()
    for line in data.decode('ascii').splitlines():
        if not line or line.startswith('#'):
            continue
        match = re.fullmatch(
            r'([a-z0-9][a-z0-9.-]{0,127})==([A-Za-z0-9.!+_-]{1,128})'
            r'(?: --hash=sha256:[0-9a-f]{64})+', line)
        _require(match is not None)
        pin = (match[1], match[2])
        _require(pin not in pins)
        pins.add(pin)
    _require(0 < len(pins) <= 512)
    return pins


def _audit_summary(status, data, expected):
    report = _json_report(data)
    _require(set(report) == {'dependencies', 'fixes'} and report['fixes'] == [])
    dependencies = report['dependencies']
    _require(isinstance(dependencies, list) and len(dependencies) == len(expected))
    observed, findings = set(), 0
    for dependency in dependencies:
        _require(isinstance(dependency, dict) and set(dependency) == {'name', 'version', 'vulns'})
        name, version = dependency['name'], dependency['version']
        _require(isinstance(name, str) and isinstance(version, str)
                 and isinstance(dependency['vulns'], list))
        pin = (re.sub(r'[-_.]+', '-', name).lower(), version)
        _require(pin in expected and pin not in observed)
        observed.add(pin)
        for vulnerability in dependency['vulns']:
            _require(isinstance(vulnerability, dict)
                     and isinstance(vulnerability.get('id'), str)
                     and vulnerability['id']
                     and isinstance(vulnerability.get('fix_versions'), list))
            findings += 1
    _require(observed == expected and status == (1 if findings else 0))
    return {'packages': len(observed), 'vulnerabilities': findings,
            'status': 'failed' if findings else 'passed'}


def _audit_file(path):
    expected = _requested_pins(path)
    status, data = _capture(_python(
        '-m', 'pip_audit', '--strict', '--disable-pip', '--require-hashes',
        '--progress-spinner', 'off', '--format', 'json', '-r', path))
    return _audit_summary(status, data, expected)


def _windows_probe_summary(report):
    fields = {'st_mode', 'st_dev', 'st_ino', 'st_nlink', 'st_size', 'st_mtime_ns',
              'st_ctime_ns', 'st_birthtime_ns', 'st_file_attributes'}
    phases = {'packaging_available', 'build_available', 'native_temp_base_exists',
              'native_temp_base_outside_clean_home', 'private_workdir_created',
              'nested_runner_succeeded'}
    _require(set(report) == {'path', 'handle', 'reader_passed', 'phases'}
             and type(report['reader_passed']) is bool
             and isinstance(report['phases'], dict) and set(report['phases']) == phases
             and all(type(value) is bool for value in report['phases'].values()))
    for key in ('path', 'handle'):
        _require(isinstance(report[key], dict) and set(report[key]) == fields
                 and all(value is None or type(value) is int for value in report[key].values()))
    passed = report['reader_passed'] and all(report['phases'].values())
    return (0 if passed else 1), {
        'status': 'passed' if passed else 'failed', 'reader_passed': report['reader_passed'],
        'phases': report['phases'],
        'differing_fields': sorted(name for name in fields if report['path'][name] != report['handle'][name]),
    }


def run_task(task):
    _require(task in TASKS)
    wheelhouse = ROOT / 'dist/dependency-wheels'
    if task in {'setup', 'audit-setup'}:
        audit = task == 'audit-setup'
        destination = ROOT / ('dist/audit-wheels' if audit else 'dist/dependency-wheels')
        destination.mkdir(parents=True, exist_ok=False)
        locks = (['requirements-audit.txt'] if audit else
                 ['requirements-build.txt', 'requirements-runtime.txt'])
        requirements = [argument for name in locks for argument in ('-r', ROOT / name)]
        _checked(_python('-m', 'pip', 'download', '--only-binary=:all:', '--require-hashes',
                         '--dest', destination, *requirements))
        _checked(_python('-m', 'pip', 'install', '--no-index', '--find-links', destination,
                         '--only-binary=:all:', '--require-hashes', *requirements))
    elif task == 'build':
        _checked(_verifier('--build'), timeout=420)
    elif task == 'verify':
        _checked(_verifier(), timeout=900)
    elif task == 'portable':
        _checked(_verifier('--portable'), timeout=900)
    elif task == 'install':
        with private_tool_directory('skillguard-install-') as work:
            requirement = work / 'verified-wheel.txt'
            _checked(_verifier('--wheel-requirements-output', requirement), timeout=900)
            # A rebuilt wheel may share its version with a prior local build.
            # Replace this package only, inside the documented virtual environment.
            _checked(_python('-m', 'pip', '--require-virtualenv', 'install', '--no-index',
                             '--no-deps', '--force-reinstall', '--require-hashes', '-r', requirement))
    elif task == 'tests':
        return _test_summary(*_capture(_python('-c', TEST_RUNNER, ROOT)))
    elif task == 'bundled-check':
        status, data = _capture(_python('-c', BUNDLED_RUNNER, ROOT))
        report = _json_report(data)
        _require(set(report) == {'skills', 'files', 'findings'}
                 and all(type(report[key]) is int and 0 <= report[key] <= 2000
                         for key in ('skills', 'files'))
                 and isinstance(report['findings'], list))
        findings = len(report['findings'])
        _require(status == (1 if findings else 0) and report['skills'] > 0)
        return status, {'status': 'failed' if findings else 'passed',
                        'skills': report['skills'], 'files': report['files'], 'findings': findings}
    elif task == 'source-check':
        status, data = _capture(_python(ROOT / 'scripts/security_checks.py'))
        match = re.fullmatch(
            rb'Tracked-source scan passed: ([0-9]+) text files; no detected secrets\. Verification disabled\.\r?\n', data)
        if status == 0 and match:
            files = int(match[1])
            _require(0 < files <= 512)
            return 0, {'status': 'passed', 'files': files, 'findings': 0}
        match = re.fullmatch(
            rb'Tracked-source scan blocked: ([0-9]+) potential secret finding\(s\)\. Details withheld\.\r?\n', data)
        _require(status == 1 and match is not None and int(match[1]) > 0)
        return 1, {'status': 'failed', 'findings': int(match[1])}
    elif task == 'audit':
        with private_tool_directory('skillguard-audit-') as work:
            runtime, tooling = work / 'runtime.txt', work / 'tooling.txt'
            _checked(_verifier('--requirements-output', runtime,
                               '--wheel-requirements-output', work / 'verified-wheel.txt'), timeout=900)
            _checked(_verifier('--audit-locks', ROOT / 'requirements-build.txt',
                               ROOT / 'requirements-audit.txt', '--audit-output', tooling))
            runtime_result, tooling_result = _audit_file(runtime), _audit_file(tooling)
        failed = bool(runtime_result['vulnerabilities'] or tooling_result['vulnerabilities'])
        return int(failed), {'status': 'failed' if failed else 'passed',
                             'runtime': runtime_result, 'tooling': tooling_result}
    elif task == 'windows-probe':
        _require(os.name == 'nt')
        with private_tool_directory('skillguard-probe-') as work:
            report = _json_report(_checked(_python('-c', WINDOWS_PROBE, ROOT, work), timeout=30))
        return _windows_probe_summary(report)
    return 0, {'status': 'passed'}


class _TaskParser(argparse.ArgumentParser):
    def error(self, message):
        raise ToolEnvironmentError('Invalid fixed maintainer task.')


def main(argv=None):
    try:
        parser = _TaskParser(prog='maintainer-task', description=__doc__)
        parser.add_argument('task', choices=TASKS)
        arguments = parser.parse_args(argv)
        status, report = run_task(arguments.task)
        print(json.dumps({'task': arguments.task, **report}, sort_keys=True))
        return status
    except Exception:
        print('Maintainer task failed; input and child diagnostics withheld.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
