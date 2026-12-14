import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from skillguard.__main__ import compare, main, scan, validate_skill

GOOD = '---\nname: demo\ndescription: Review a staged skill.\n---\n# Review\n'

class SkillGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'skills'
        self.root.mkdir()
        self.skill = self.root / 'demo' / 'SKILL.md'
        self.skill.parent.mkdir()
        self.skill.write_text(GOOD, encoding='utf-8')

    def codes(self):
        return {x['code'] for x in scan(self.root)['findings']}

    def test_valid(self):
        self.assertEqual(scan(self.root)['findings'], [])

    def test_missing_frontmatter(self):
        self.assertIn('frontmatter', {x['code'] for x in validate_skill('# x', 'demo/SKILL.md')})

    def test_duplicate_yaml(self):
        self.skill.write_text(GOOD.replace('name: demo', 'name: demo\nname: demo'))
        self.assertIn('frontmatter-yaml', self.codes())

    def test_yaml_alias(self):
        self.skill.write_text(GOOD.replace('name: demo', 'name: &n demo\nother: *n'))
        self.assertIn('frontmatter-yaml', self.codes())

    def test_unsafe_yaml_tag(self):
        self.skill.write_text(GOOD.replace('name: demo', 'name: !!python/object:builtins.object {}'))
        self.assertIn('frontmatter-yaml', self.codes())

    def test_folder_mismatch(self):
        self.skill.write_text(GOOD.replace('name: demo', 'name: another'))
        self.assertIn('folder-name', self.codes())

    def test_empty_body(self):
        self.skill.write_text(GOOD.replace('# Review', ''))
        self.assertIn('empty-body', self.codes())

    def test_secret_redaction(self):
        synthetic = 'gh' + 'p_' + 'X' * 36
        self.skill.write_text(GOOD + synthetic)
        report = scan(self.root)
        self.assertIn('github-token', {x['code'] for x in report['findings']})
        self.assertNotIn(synthetic, json.dumps(report))

    def test_environment_file(self):
        (self.root / '.env').write_text('KEY=placeholder')
        self.assertIn('environment-file', self.codes())

    def test_invalid_utf8(self):
        (self.root / 'broken.md').write_bytes(b'\xff')
        self.assertIn('decode-error', self.codes())

    def test_size_limit(self):
        (self.root / 'big.md').write_bytes(b'x' * 1_000_001)
        self.assertIn('size-limit', self.codes())

    def test_symlink(self):
        try:
            (self.root / 'link.md').symlink_to(self.skill)
        except OSError:
            self.skipTest('symlinks unavailable')
        self.assertIn('non-regular-file', self.codes())

    def test_manifest_changes(self):
        before = scan(self.root)['manifest']
        self.skill.write_text(GOOD + 'Changed')
        (self.root / 'new.md').write_text('new')
        delta = compare(before, scan(self.root)['manifest'])
        self.assertEqual(delta['changed'], ['demo/SKILL.md'])
        self.assertEqual(delta['added'], ['new.md'])
        self.skill.unlink()
        self.assertEqual(compare(before, scan(self.root)['manifest'])['removed'], ['demo/SKILL.md'])

    def test_cli_verify(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(['manifest', str(self.root)]), 0)
        baseline = Path(self.temp.name) / 'baseline.json'
        baseline.write_text(output.getvalue())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['verify', str(self.root), str(baseline)]), 0)
            self.skill.write_text(GOOD + 'change')
            self.assertEqual(main(['verify', str(self.root), str(baseline)]), 1)

    def test_no_skills(self):
        self.skill.unlink()
        self.assertIn('no-skills', self.codes())

if __name__ == '__main__':
    unittest.main()
