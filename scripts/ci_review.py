"""Entry point for the pinned Linux composite action. Log counts, never candidate data."""
import sys

if __name__ == '__main__' and (not sys.flags.isolated or not sys.flags.no_site):
    raise SystemExit('Use python -I -S for the action.')

from collections import Counter
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def review(workspace, path, profile, strict):
    from skillguard.__main__ import scan
    from skillguard.filesystem import is_link
    from skillguard.metadata import PROFILES
    from skillguard.policy import inspectable_path
    from skillguard.report import report

    if profile not in PROFILES or strict not in {'true', 'false'} or not inspectable_path(path):
        raise ValueError('Invalid action input.')
    target = workspace
    for part in path.split('/'):
        target = target / part
        if is_link(target.lstat()):
            raise ValueError('Linked workspace path.')
    data, status = report(scan(target, profile=profile), profile, strict == 'true')
    print(f"SkillGuard {data['status']} | {data['skills']} skills | {data['files']} files hashed")
    totals = Counter(item['code'] for item in data['findings'])
    for rule in sorted(totals):
        print(f'  {rule}: {totals[rule]}')
    return status


def action():
    # Always import the action's pinned scanner. Do not run or import files
    # from the checkout being inspected, including its requirements or setup.
    sys.path.insert(0, str(ROOT))
    from scripts.process_limits import run_bounded
    from scripts.tool_environment import isolated_tool_environment, private_tool_directory

    workspace = Path(os.environ['GITHUB_WORKSPACE'])
    if not workspace.is_absolute() or not workspace.is_dir() or workspace.is_symlink():
        raise ValueError('Invalid workspace.')
    with private_tool_directory('skillguard-ci-') as work, isolated_tool_environment() as env:
        site = work / 'runtime'
        status, _, _ = run_bounded(
            [sys.executable, '-I', '-m', 'pip', 'install', '--disable-pip-version-check',
             '--only-binary=:all:', '--require-hashes', '--no-deps', '--no-cache-dir',
             '--target', str(site), '-r', str(ROOT / 'requirements-runtime.txt')],
            cwd=work, env=env, timeout=180, max_output_bytes=2_000_000,
        )
        if status != 0:
            raise RuntimeError('Locked dependency installation failed.')
        sys.path.insert(1, str(site))
        return review(workspace, os.environ['SG_PATH'], os.environ['SG_PROFILE'], os.environ['SG_STRICT'])


if __name__ == '__main__':
    try:
        raise SystemExit(action())
    except Exception:
        print('SkillGuard could not complete. Check the relative input path, profile and locked runtime.',
              file=sys.stderr)
        raise SystemExit(2)
