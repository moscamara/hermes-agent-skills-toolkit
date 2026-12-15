"""Explicit opt-in inspection of known user skill locations, without reading agent configs."""
from contextlib import contextmanager
from pathlib import Path
import stat

from .filesystem import is_link, TraversalError, walk_tree
from .metadata import issue
from .policy import inspectable_path


LOCATIONS = (
    ('.agents/skills', 'generic'),
    ('.codex/skills', 'codex'),
    ('.claude/skills', 'claude'),
    ('.hermes/skills', 'hermes'),
    ('.cursor/skills', 'cursor'),
    ('.openclaw/skills', 'openclaw'),
    ('.openclaw/workspace/skills', 'openclaw'),
)
SHARED = {'codex', 'cursor', 'openclaw'}
INSTALLED_ENTRIES = 10_000
INSTALLED_BYTES = 64_000_000


def _directory(home, location):
    current = home
    for part in location.split('/'):
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            return None
        if is_link(info) or not stat.S_ISDIR(info.st_mode):
            raise ValueError('Unsupported installed root')
    return current


def scan_installed(profile, scanner):
    home = Path.home()
    roots, sources, findings = [], [], []
    skill_paths = []
    files = skills = 0
    for location, default in LOCATIONS:
        if profile not in ('auto', 'generic', default) and not (default == 'generic' and profile in SHARED):
            continue
        policy = default if profile == 'auto' else profile
        try:
            folder = _directory(home, location)
            if folder is None:
                continue
            roots.append(folder)
            result = scanner(folder, profile=policy, installed=True)
        except (OSError, ValueError, RuntimeError):
            result = {'files': 0, 'skills': 0, 'findings': [
                issue('.', 'installed-root', 'Cannot inspect this location. Check permissions or links.')]}
        skill_paths.extend(location + '/' + p for p in result.get('skill_paths', []))
        skills += result['skills']
        files += result['files']
        sources.append({'source': location, 'profile': policy, 'skills': result['skills'],
                        'files': result['files'], 'findings': len(result['findings'])})
        for finding in result['findings']:
            relative = finding['path']
            path = location if relative == '.' else location + '/' + relative
            findings.append({**finding, 'path': path})
    if not sources:
        raise FileNotFoundError('No installed locations')
    if not skills and not findings:
        findings.append(issue('.', 'no-skills', 'No SKILL.md files found in the selected locations.'))
    return {'files': files, 'skills': skills, 'skill_paths': skill_paths,
            'findings': findings, 'sources': sources}, roots


@contextmanager
def installed_entries(root, *, skip_dirs, max_depth):
    """Discover by name only; never open unrelated registry or top-level files.

    The second pass scans complete trees below skill directories. As for an
    explicit root, the installation must remain static with trusted ancestors.
    """
    def allowed(path):
        return (not path.startswith('.') or path.split('/')[0] == '.system') and inspectable_path(path)

    def walk():
        return walk_tree(root, max_entries=INSTALLED_ENTRIES, max_depth=max_depth,
                         skip_dirs=skip_dirs, path_filter=allowed)

    def marker(entry):
        # A marker at the registry root must never bring unrelated local
        # files into scope. A directory or link cannot designate a skill.
        return (entry.error is None and entry.name.casefold() == 'skill.md'
                and '/' in entry.relative and not is_link(entry.info)
                and stat.S_ISREG(entry.info.st_mode) and entry.info.st_nlink == 1)

    folders = set()
    with walk() as catalog:
        for entry in catalog:
            if marker(entry):
                folders.add(entry.relative.rpartition('/')[0])

    def selected(entries):
        observed = set()
        for entry in entries:
            path = entry.relative
            if path.startswith('.') and path.split('/')[0] != '.system':
                continue
            if marker(entry):
                observed.add(path.rpartition('/')[0])
            elif entry.error is None and entry.name.casefold() == 'skill.md' and not is_link(entry.info):
                entry.error = 'installed-marker'
            if entry.error is not None or is_link(entry.info):
                yield entry
                continue
            parent = path.rpartition('/')[0]
            while parent and parent not in folders:
                parent = parent.rpartition('/')[0]
            if parent in folders:
                yield entry
        if observed != folders:
            raise TraversalError('directory-changed')

    with walk() as entries:
        yield selected(entries)
