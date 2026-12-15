"""User-visible workflows: text, machine-readable reports and saved baselines."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from skillguard.__main__ import main


class CommandTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.root = self.work / 'demo'
        self.root.mkdir()
        self.skill = self.root / 'SKILL.md'
        self.skill.write_text('---\nname: demo\ndescription: Try it.\n---\nTest.\n', encoding='utf-8')

    def cli(self, *args, status=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main(list(map(str, args)))
            except SystemExit as error:
                code = error.code
        self.assertEqual(code, status, (out.getvalue() + err.getvalue())[:500])
        self.assertNotIn(str(self.work), err.getvalue() + out.getvalue())
        self.err = err.getvalue()
        return out.getvalue()

    def test_scan_status_and_exit_codes(self):
        summary = self.cli('scan', self.root)
        self.assertIn('PASS', summary)
        self.assertIn('1 skill found   1 file hashed', summary)
        (self.root / 'fetch.js').write_text('fetch("https://example.invalid")', encoding='utf-8')
        self.assertIn('REVIEW', self.cli('scan', self.root))
        report = json.loads(self.cli('scan', self.root, '--strict', '--format', 'json', status=1))
        self.assertEqual(report['status'], 'REVIEW')
        self.assertEqual(report['summary'], {'errors': 0, 'warnings': 1})
        self.assertEqual(report['findings'][0]['code'], 'network-access')
        self.assertFalse('manifest' in report)
        self.assertEqual(report['profile'], 'generic')
        self.assertEqual(self.cli('scan', self.work / 'missing', status=2), '')
        self.assertIn('Inspection failed', self.err)

    def test_html_is_static_escaped_and_never_echoes_file_contents(self):
        marker = 'gh' + 'p_' + 'X' * 36
        (self.root / 'A&B.py').write_text(marker + '\n' + '<script>hello</script>', encoding='utf-8')
        path = self.work / 'review.html'
        self.cli('scan', self.root, '--format', 'html', '--output', path, status=1)
        page = path.read_text(encoding='utf-8')
        for text in ['Content-Security-Policy', 'BLOCKED', 'A&amp;B.py', 'github-token']:
            self.assertIn(text, page)
        for text in ['<script', marker, 'A&B.py', 'https://', str(self.work)]:
            self.assertNotIn(text, page)
        self.assertEqual(self.cli('scan', self.root, '--output', path, status=2), '')
        self.assertIn('already exists', self.err)
        self.assertEqual(path.read_text(encoding='utf-8'), page)

    def test_new_reports_never_write_in_candidate(self):
        path = self.root / 'review.json'
        self.cli('scan', self.root, '--format', 'json', '--output', path, status=2)
        self.assertFalse(path.exists())
        self.assertIn('outside', self.err)

    def test_baseline_create_and_verify_are_compatible_with_old_format(self):
        target = self.work / 'accepted.json'
        (self.root / 'notes.md').write_text('Notes', encoding='utf-8')
        self.cli('baseline', 'create', self.root, target)
        saved = target.read_bytes()
        self.assertEqual(json.loads(saved), json.loads(self.cli('manifest', self.root)))
        self.cli('verify', self.root, target)
        self.assertIn('PASS', self.cli('baseline', 'verify', self.root, target))
        (self.root / 'notes.md').unlink()
        (self.root / 'new.md').write_text('Test', encoding='utf-8')
        self.skill.write_text(self.skill.read_text(encoding='utf-8') + 'Edit.', encoding='utf-8')
        for fmt in ['text', 'html', 'json']:
            result = self.cli('baseline', 'verify', self.root, target, '--format', fmt, status=1)
            for substring in ['notes.md', 'SKILL.md', 'new.md', 'CHANGED']:
                self.assertIn(substring, result)
        self.cli('baseline', 'create', self.root, target, status=2)
        self.assertEqual(target.read_bytes(), saved)

    def test_rejected_baseline_never_creates_output(self):
        target = self.work / 'rejected.json'
        (self.root / 'node_modules').mkdir()
        self.cli('baseline', 'create', self.root, target, status=1)
        self.assertFalse(target.exists())
        self.assertIn('excluded-directory', self.err)
        self.cli('baseline', 'verify', self.root, target, status=2)
        self.assertIn('baseline', self.err)

    def test_version_and_help(self):
        from skillguard import __version__
        self.assertIn(__version__, self.cli('--version'))
        self.assertIn('baseline', self.cli('--help'))

    def test_long_reviews_group_repeated_findings_without_losing_json_rows(self):
        for i in range(50):
            (self.root / f'client{i:02d}.js').write_text('fetch("https://example.invalid")', encoding='utf-8')
        (self.root / 'zzz.py').write_text('# fixture\nprint("~/.ssh/test")', encoding='utf-8')
        text = self.cli('scan', self.root, status=1)
        self.assertLess(text.index('sensitive-path'), text.index('network-access'))
        self.assertIn('50', text)
        self.assertIn('--format json', text)
        html = self.cli('scan', self.root, '--format', 'html', status=1)
        self.assertIn('<details', html)
        self.assertEqual(html.count('network-access'), 1)
        self.assertIn('client49.js:1', html)
        data = json.loads(self.cli('scan', self.root, '--format', 'json', status=1))
        self.assertEqual(len(data['findings']), 51)

    def test_strict_review_and_invalid_trust_decisions_are_clear(self):
        (self.root / 'launch.py').write_text('subprocess.run([])', encoding='utf-8')
        text = self.cli('scan', self.root, '--strict', status=1)
        self.assertIn('strict', text)
        self.assertIn('REVIEW', text)
        self.cli('baseline', 'create', self.root, self.root / 'test.json', status=2)
        self.assertFalse((self.root / 'test.json').exists())
        self.cli('baseline', 'create', self.root, self.work / 'new.json', '--strict', status=1)
        self.assertFalse((self.work / 'new.json').exists())

    def test_excluding_new_files_cannot_confirm_a_whole_baseline(self):
        baseline = self.work / 'trusted.json'
        self.cli('baseline', 'create', self.root, baseline)
        (self.root / 'node_modules').mkdir()
        report = json.loads(self.cli('baseline', 'verify', self.root, baseline, '--format', 'json', status=1))
        self.assertEqual(report['status'], 'BLOCKED')
        self.assertIn('excluded-directory', {x['code'] for x in report['findings']})

    def test_protected_baseline_name_is_refused(self):
        baseline = self.work / '.env'
        baseline.write_text(self.cli('manifest', self.root), encoding='utf-8')
        self.cli('verify', self.root, baseline, status=2)
        self.assertIn('baseline', self.err)

    def test_output_through_a_link_into_the_skill_is_refused(self):
        target = self.work / 'linked'
        try:
            target.symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest('Directory symlinks unavailable')
        self.cli('scan', self.root, '--output', target / 'out.html', status=2)
        self.assertFalse((self.root / 'out.html').exists())

    def test_option_abbreviations_cannot_broaden_an_inspection(self):
        with patch('pathlib.Path.home', side_effect=AssertionError('must not inspect')):
            self.cli('scan', '--inst', status=2)

    def test_collection_triage_keeps_shared_findings_separate(self):
        other = self.root / 'tools' / 'child'
        other.mkdir(parents=True)
        (other / 'SKILL.md').write_text('---\nname: child\ndescription: Test.\n---\nOK.\n', encoding='utf-8')
        (other / 'client.js').write_text('fetch("https://example.invalid")', encoding='utf-8')
        (self.root / 'bad.key').write_bytes(b'fixture')
        (self.work / 'shared.pem').write_bytes(b'fixture')
        report = json.loads(self.cli('scan', self.work, '--format', 'json', status=1))
        self.assertEqual(report['summary'], {'errors': 2, 'warnings': 1})
        self.assertEqual([(r['errors'], r['warnings']) for r in report['by_skill']], [(1, 0), (0, 1)])
        self.assertEqual(report['by_skill'][0]['path'], 'demo/SKILL.md')
        page = self.cli('scan', self.work, '--format', 'html', status=1)
        self.assertIn('Skills with errors · 1 folder<', page)
        self.assertIn('demo/SKILL.md', page)
        self.assertIn('shared.pem', page)
        self.assertIn('Skills with errors', self.cli('scan', self.work, status=1))

    def test_new_outputs_cannot_masquerade_as_local_credential_files(self):
        for name in ['.env', 'credentials.json', 'Cookies.txt']:
            target = self.work / name
            self.cli('scan', self.root, '--output', target, status=2)
            self.cli('baseline', 'create', self.root, target, status=2)
            self.assertFalse(target.exists())
