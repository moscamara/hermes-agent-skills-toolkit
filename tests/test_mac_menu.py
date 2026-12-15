"""Exercise the local launcher with drag-and-drop paths. No shell parsing or execution."""
from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
import shlex
import tempfile
import unittest
from unittest.mock import patch

from macos.menu import run
from skillguard.__main__ import main


class MenuTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.app = self.work / 'SkillGuard Mac'
        self.app.mkdir()
        self.folder = self.work / 'Project คู่มือ' / 'demo'
        self.folder.mkdir(parents=True)
        self.skill = self.folder / 'SKILL.md'
        self.skill.write_text('---\nname: demo\ndescription: Review.\n---\n# Demo\n', encoding='utf-8')

    def choose(self, *answers):
        with patch('builtins.input', side_effect=answers), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return run(main, self.app)

    def test_scan_dragged_path_and_preserve_existing_results(self):
        native = str(self.folder)
        # Finder uses POSIX escaping. A literal backslash in the simulated
        # input (including a Windows separator on CI) must itself be escaped.
        escaped = native.replace('\\', '\\\\').replace(' ', '\\ ')
        self.assertEqual(shlex.split(escaped), [native])
        for value in [native, shlex.quote(native), escaped]:
            self.assertEqual(self.choose('1', value, ''), 0)
        reports = list(self.app.glob('*.html'))
        self.assertEqual(len(reports), 3)
        self.assertTrue(all('PASS' in p.read_text(encoding='utf-8') for p in reports))

    def test_review_baseline_with_private_name(self):
        self.assertEqual(self.choose('3', str(self.folder), '', 'YES'), 0)
        target, = self.app.glob('*.json')
        self.skill.write_text(self.skill.read_text(encoding='utf-8') + 'Changed', encoding='utf-8')
        self.assertEqual(self.choose('4', str(self.folder), '', str(target)), 1)
        report, = self.app.glob('*.html')
        self.assertIn('CHANGED', report.read_text(encoding='utf-8'))

    def test_bad_input_or_cancel_does_not_create_a_report(self):
        self.assertEqual(self.choose('0'), 0)
        self.assertEqual(self.choose('1', ''), 2)
        self.assertEqual(self.choose('3', str(self.folder), '', ''), 0)
        self.assertEqual(self.choose('1', str(self.folder), '--installed'), 2)
        self.assertEqual(list(self.app.iterdir()), [])
