"""Only synthetic homes are used in tests. Never read a real agent configuration."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from skillguard.__main__ import main


class InstalledTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        home = patch.object(Path, 'home', return_value=self.home)
        home.start()
        self.addCleanup(home.stop)

    def put(self, path):
        skill = self.home / path / 'SKILL.md'
        skill.parent.mkdir(parents=True)
        skill.write_text(f'---\nname: {skill.parent.name}\ndescription: ' + 'a'*70 + '\n---\nReview.\n',
                         encoding='utf-8')
        return skill.parent

    def invoke(self, *args, status=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main(['scan', '--installed', '--format', 'json', *args])
            except SystemExit as e:
                code = e.code
        self.assertEqual(code, status, err.getvalue()[:500])
        self.assertNotIn(str(self.home), out.getvalue() + err.getvalue())
        self.assertNotIn('never-echo', out.getvalue() + err.getvalue())
        return json.loads(out.getvalue()) if out.getvalue() else None

    def test_discovery_selects_known_locations_and_preserves_namespace(self):
        self.put('.codex/skills/demo')
        self.put('.agents/skills/demo')
        self.put('.claude/skills/demo')
        self.put('.hermes/skills/topics/demo')
        self.put('.cursor/skills/demo')
        self.put('.openclaw/skills/demo')
        self.put('Documents/private-project/skills/demo')
        report = self.invoke()
        self.assertEqual((report['skills'], report['files']), (6, 6))
        self.assertEqual(len(report['sources']), 6)
        self.assertEqual(report['profile'], 'auto')
        self.assertEqual([i['path'] for i in report['findings']], ['.hermes/skills/topics/demo/SKILL.md'])
        self.assertEqual(self.invoke('--profile', 'codex')['skills'], 2)
        self.assertEqual(self.invoke('--profile', 'claude')['skills'], 1)
        self.invoke('--strict', status=1)
        self.assertEqual(self.invoke('--strict', '--profile', 'generic')['status'], 'PASS')

    def test_does_not_read_unrelated_files_or_internal_registry(self):
        self.put('.codex/skills/.system/example')
        root = self.home / '.codex/skills'
        (root / 'never-echo').write_text('gh' + 'p_' + 'X'*36, encoding='utf-8')
        (root / '.hub').mkdir()
        (root / '.hub/never-echo').write_text('example', encoding='utf-8')
        report = self.invoke()
        self.assertEqual(report['files'], 1)
        self.assertEqual(report['status'], 'PASS')

    def test_skips_alias_and_does_not_follow_agent_home_link(self):
        real = self.put('.agents/skills/demo')
        outside = self.put('outside/skills/never-echo')
        try:
            (real.parent / 'shortcut').symlink_to(outside, target_is_directory=True)
            (self.home / '.claude').symlink_to(self.home / 'outside', target_is_directory=True)
        except OSError:
            self.skipTest('Directory symlinks unavailable')
        report = self.invoke(status=1)
        self.assertEqual(report['skills'], 1)
        self.assertEqual({f['code'] for f in report['findings']}, {'installed-link', 'installed-root'})

    def test_empty_and_ambiguous_requests_fail(self):
        self.invoke(status=2)
        self.put('.codex/skills/demo')
        self.invoke('never-echo', status=2)
        self.invoke('--output', str(self.home / '.codex/skills/report.json'), status=2)
        self.assertFalse((self.home / '.codex/skills/report.json').exists())

    def test_misplaced_marker_cannot_expand_reads_to_the_whole_registry(self):
        real = self.put('.codex/skills/demo')
        for target in (real.parent, real.parent / 'other-project'):
            target.mkdir(exist_ok=True)
            (target / 'never-echo').write_text('gh' + 'p_' + 'X'*36, encoding='utf-8')
        (real.parent / 'SKILL.md').write_text('Unrelated file.', encoding='utf-8')
        (real.parent / 'other-project' / 'SKILL.md').mkdir()
        result = self.invoke(status=1)
        self.assertEqual((result['skills'], result['files']), (1, 1))
        self.assertEqual([f['code'] for f in result['findings']], ['installed-marker'] * 2)

    def test_skills_with_errors_come_first_across_locations(self):
        first = self.put('.agents/skills/demo')
        (first / 'launch.py').write_text('subprocess.run([])', encoding='utf-8')
        self.put('.codex/skills/demo')
        third = self.put('.claude/skills/demo')
        (third / 'bad.key').write_text('placeholder', encoding='utf-8')
        report = self.invoke(status=1)
        rows = report['by_skill']
        self.assertEqual([r['path'] for r in rows], ['.claude/skills/demo/SKILL.md',
                          '.agents/skills/demo/SKILL.md', '.codex/skills/demo/SKILL.md'])
        self.assertEqual(rows[0]['error_rules'], ['credential-store'])
        self.assertEqual([(r['errors'], r['warnings']) for r in rows], [(1, 0), (0, 1), (0, 0)])
