"""Run the action's review stage using a temporary workspace and inert inputs."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest

import yaml
from scripts import ci_review


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name)
        self.root = self.workspace / 'samples'
        self.skill = self.root / 'demo' / 'SKILL.md'
        self.skill.parent.mkdir(parents=True)
        self.skill.write_text('---\nname: demo\ndescription: Review.\n---\nRead.\n', encoding='utf-8')

    def review(self, status=0, profile='generic', strict='true', path='samples'):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(ci_review.review(self.workspace, path, profile, strict), status)
        self.assertNotIn(str(self.workspace), out.getvalue())
        return out.getvalue()

    def test_action_uses_environment_for_arguments(self):
        action = yaml.safe_load((Path(__file__).resolve().parents[1] / 'action.yml').read_text(encoding='utf-8'))
        self.assertEqual(action['runs']['using'], 'composite')
        self.assertEqual(action['inputs']['strict']['default'], 'true')
        for step in action['runs']['steps']:
            if 'uses' in step:
                self.assertRegex(step['uses'], r'@[0-9a-f]{40}$')
            if 'run' in step:
                self.assertNotIn('inputs.', step['run'])
                self.assertIn('python -I -S', step['run'])

    def test_minimal_summary_does_not_emit_paths_or_source(self):
        self.assertIn('PASS', self.review())
        path = self.root / 'never-echo.js'
        path.write_text('fetch("https://example.invalid")', encoding='utf-8')
        output = self.review(1)
        self.assertIn('network-access', output)
        self.assertNotIn('never-echo', output)
        self.assertNotIn('example.invalid', output)
        self.assertIn('REVIEW', self.review(0, strict='false'))
        path.write_text('gh' + 'p_' + 'X'*36, encoding='utf-8')
        self.assertIn('BLOCKED', self.review(1, strict='false'))

    def test_no_path_escapes_or_ambiguous_inputs(self):
        for args in [dict(path='../outside'), dict(path=str(self.root)), dict(path='a/../samples'),
                     dict(path='.'), dict(path='.ssh'), dict(profile='bogus'), dict(strict='not-true')]:
            with self.assertRaises(ValueError):
                self.review(**args)

    def test_action_rejects_a_symlink_in_any_component(self):
        try:
            (self.workspace / 'alias').symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest('Directory symlinks unavailable')
        with self.assertRaises(ValueError):
            self.review(path='alias/demo')
