import contextlib
import io
import json
import os
from unittest.mock import patch
import tempfile
import unittest
from pathlib import Path

from skillguard.__main__ import compare, main, scan, validate_skill, load_baseline, safe_relative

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

    def test_single_skill_root(self):
        self.assertEqual(scan(self.skill.parent)['findings'], [])
        self.skill.write_text(GOOD.replace('name: demo', 'name: wrong'), encoding='utf-8')
        self.assertIn('folder-name', {x['code'] for x in scan(self.skill.parent)['findings']})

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

    def test_malformed_yaml_tags_are_redacted_and_scan_continues(self):
        synthetic = 'gh' + 'p_' + 'X' * 36
        second = self.root / 'other' / 'SKILL.md'
        second.parent.mkdir()
        second.write_text(GOOD.replace('name: demo', 'name: other'), encoding='utf-8')
        for metadata in [
            'extra: !!bool ' + synthetic,
            'extra: !!int ""', 'extra: !!int "+"',
            'extra: !!float ""', 'extra: !!float "+"',
            'extra: !!timestamp nope', 'extra: !!timestamp {=: demo}',
            'extra: !!map [a]', 'extra: !!set [a]',
            '!!map [a]', '!!set [a]',
        ]:
            with self.subTest(metadata=metadata.split()[0:2]):
                prefix = '' if metadata.startswith('!!') else 'name: demo\ndescription: Review.\n'
                self.skill.write_text('---\n' + prefix + metadata + '\n---\n' + synthetic, encoding='utf-8')
                output, errors = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                    self.assertEqual(main(['check', str(self.root), '--strict']), 1)
                report = json.loads(output.getvalue())
                self.assertEqual(report['skills'], 2)
                self.assertEqual(report['files'], 2)
                self.assertIn('frontmatter-yaml', {x['code'] for x in report['findings']})
                self.assertIn('github-token', {x['code'] for x in report['findings']})
                self.assertEqual(errors.getvalue(), '')
                self.assertNotIn(synthetic, output.getvalue())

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

    def test_secret_in_filename_redacted(self):
        synthetic = 'gh' + 'p_' + 'X' * 36
        (self.root / (synthetic + '.md')).write_text('harmless')
        report = scan(self.root)
        self.assertIn('unsafe-path', {x['code'] for x in report['findings']})
        self.assertNotIn(synthetic, json.dumps(report))

    def test_embedded_secret_in_filename_redacted_in_all_commands(self):
        synthetic = 'gh' + 'p_' + 'X' * 36
        (self.root / ('backup_' + synthetic + '.md')).write_text('harmless', encoding='utf-8')
        baseline = Path(self.temp.name) / 'baseline.json'
        baseline.write_text('{"format":1,"files":{}}', encoding='utf-8')
        for command in ['check', 'manifest', 'verify']:
            with self.subTest(command=command):
                output, errors = io.StringIO(), io.StringIO()
                args = [command, str(self.root)] + ([str(baseline)] if command == 'verify' else [])
                with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                    self.assertEqual(main(args), 1)
                report = output.getvalue() + errors.getvalue()
                self.assertIn('unsafe-path', report)
                self.assertNotIn(synthetic, report)

    def test_embedded_secret_patterns_in_text(self):
        patterns = {
            'github-token': 'gh' + 'p_' + 'X' * 36,
            'openai-key-like': 's' + 'k-proj-' + 'X' * 40,
            'telegram-token-like': '123456789' + ':' + 'X' * 35,
            'aws-key-like': 'AK' + 'IA' + 'X' * 16,
        }
        for expected, synthetic in patterns.items():
            with self.subTest(rule=expected):
                self.skill.write_text(GOOD + 'backup_' + synthetic + '_suffix', encoding='utf-8')
                report = scan(self.root)
                self.assertIn(expected, {x['code'] for x in report['findings']})
                self.assertNotIn(synthetic, json.dumps(report))

    def test_unicode_path_policy(self):
        for character in ['\x85', '\u202e', '\u2066', '\udcff', '\u2028', '\u2029']:
            with self.subTest(character=ascii(character)):
                self.assertFalse(safe_relative('demo/' + character + 'note.md'))
        self.assertTrue(safe_relative('demo/คู่มือ.md'))
        (self.root / 'คู่มือ.md').write_text('คู่มือ', encoding='utf-8')
        self.assertEqual(scan(self.root)['findings'], [])

    def test_long_task_and_risk_names_are_not_openai_keys(self):
        for filename in ['task-review-the-security-of-the-new-application.md',
                         'risk-assessment-for-the-current-library-and-tools.md']:
            with self.subTest(filename=filename):
                self.assertTrue(safe_relative(filename))
                (self.root / filename).write_text(filename, encoding='utf-8')
        self.assertEqual(scan(self.root)['findings'], [])

    def test_extensionless_secret(self):
        (self.root / 'config').write_text('gh' + 'p_' + 'X' * 36)
        self.assertIn('github-token', self.codes())

    def test_binary_strict(self):
        (self.root / 'file.bin').write_bytes(b'\x00\xff')
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['check', str(self.root)]), 0)
            self.assertEqual(main(['check', str(self.root), '--strict']), 1)

    def test_exclusion_strict(self):
        (self.root / 'node_modules').mkdir()
        self.assertIn('excluded-directory', self.codes())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['check', str(self.root), '--strict']), 1)

    def test_manifest_warnings_visible_and_strict_refuses(self):
        (self.root / 'node_modules').mkdir()
        (self.root / 'asset.bin').write_bytes(b'\x00\xff')
        output, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            self.assertEqual(main(['manifest', str(self.root)]), 0)
        self.assertEqual(json.loads(output.getvalue())['format'], 1)
        self.assertEqual({x['code'] for x in json.loads(errors.getvalue())},
                         {'excluded-directory', 'unscanned-content'})
        output, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            self.assertEqual(main(['manifest', str(self.root), '--strict']), 1)
        self.assertEqual(output.getvalue(), '')
        self.assertIn('unscanned-content', errors.getvalue())

    def test_entry_budget(self):
        for i in range(5):
            (self.root / f'{i}.txt').write_text('x')
        with patch('skillguard.__main__.MAX_ENTRIES', 3):
            self.assertIn('entry-limit', self.codes())

    def test_total_byte_budget(self):
        (self.root / 'large.txt').write_text('x' * 100)
        with patch('skillguard.__main__.MAX_TOTAL_BYTES', 10):
            self.assertIn('byte-budget', self.codes())

    def test_hard_link(self):
        try:
            os.link(self.skill, self.root / 'hardlink.md')
        except OSError:
            self.skipTest('hard links unavailable')
        self.assertIn('non-regular-file', self.codes())

    def test_fifo(self):
        if not hasattr(os, 'mkfifo'):
            self.skipTest('FIFO unavailable')
        os.mkfifo(self.root / 'pipe')
        self.assertIn('non-regular-file', self.codes())

    def test_deep_yaml(self):
        body = GOOD.replace('name: demo', 'name: demo\nnested: ' + '[' * 80 + '0' + ']' * 80)
        self.skill.write_text(body)
        self.assertIn('frontmatter-yaml', self.codes())

    def test_many_yaml_nodes(self):
        body = GOOD.replace('name: demo', 'name: demo\nmany: [' + ', '.join(['0'] * 1100) + ']')
        self.skill.write_text(body)
        self.assertIn('frontmatter-yaml', self.codes())

    def test_manifest_duplicate_keys(self):
        baseline = Path(self.temp.name) / 'baseline.json'
        baseline.write_text('{"format":1,"format":1,"files":{}}')
        with self.assertRaises(ValueError):
            load_baseline(baseline, self.root)

    def test_baseline_nonfinite_and_escaped_duplicates(self):
        baseline = Path(self.temp.name) / 'baseline.json'
        for data in [
            '{"format":NaN,"files":{}}',
            '{"format":1,"files":{"demo/SKILL.md":Infinity}}',
            '{"format":1,"files":{"a":"' + '0' * 64 + '","\\u0061":"' + '1' * 64 + '"}}',
        ]:
            with self.subTest(data=data[:30]):
                baseline.write_text(data, encoding='utf-8')
                with self.assertRaises(ValueError):
                    load_baseline(baseline, self.root)

    def test_invalid_baseline_paths_and_format(self):
        baseline = Path(self.temp.name) / 'baseline.json'
        for value in [
            {'format': True, 'files': {}},
            {'format': 1, 'files': {'../outside': '0' * 64}},
            {'format': 1, 'files': {'/outside': '0' * 64}},
            {'format': 1, 'files': {'gh' + 'p_' + 'X' * 36: '0' * 64}},
        ]:
            baseline.write_text(json.dumps(value))
            with self.assertRaises(ValueError):
                load_baseline(baseline, self.root)

    def test_baseline_size(self):
        baseline = Path(self.temp.name) / 'baseline.json'
        baseline.write_text('x' * 100)
        with patch('skillguard.__main__.MAX_BASELINE_BYTES', 10):
            with self.assertRaises(ValueError):
                load_baseline(baseline, self.root)

    def test_baseline_inside_root(self):
        baseline = self.root / 'baseline.json'
        baseline.write_text('{"format":1,"files":{}}')
        with self.assertRaises(ValueError):
            load_baseline(baseline, self.root)

if __name__ == '__main__':
    unittest.main()
