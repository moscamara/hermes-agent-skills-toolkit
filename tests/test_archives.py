"""Synthetic ZIPs only. No member should ever be extracted to the filesystem."""
import contextlib
import io
import json
from pathlib import Path
import stat
import struct
import tempfile
import unittest
import zipfile

from skillguard.__main__ import main


GOOD = b'---\nname: demo\ndescription: Review a staged skill.\n---\nReview.\n'


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.path = self.work / 'release.zip'

    def write(self, files, method=zipfile.ZIP_DEFLATED):
        with zipfile.ZipFile(self.path, 'w', compression=method) as z:
            for name, body in files:
                z.writestr(name, body)

    def inspect(self, status=1, profile='generic'):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(['scan', str(self.path), '--format', 'json', '--profile', profile])
        self.assertEqual(code, status, (out.getvalue() + err.getvalue())[:250])
        self.assertEqual(list(self.work.iterdir()), [self.path])
        return json.loads(out.getvalue())

    def test_directory_and_flat_zip(self):
        for method in [zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED]:
            self.write([('demo/', b''), ('demo/SKILL.md', GOOD), ('demo/คู่มือ.txt', b'Test')], method)
            result = self.inspect(0)
            self.assertEqual((result['skills'], result['files'], result['status']), (1, 2, 'PASS'))
        self.path = self.path.rename(self.work / 'download.skill')
        self.write([('SKILL.md', GOOD)])
        self.assertEqual(self.inspect(0)['skills'], 1)
        self.write([('wrong/SKILL.md', GOOD)])
        self.assertEqual(self.inspect()['findings'][0]['code'], 'folder-name')

    def test_paths_and_collisions_block_the_archive(self):
        for bad in ['../loose', '/outside', 'C:/temp', 'x//y', 'demo/NUL.txt', 'demo/./test', 'demo/skill.MD',
                    'DEMO/other', 'demo', 'demo/SKILL.md/child']:
            with self.subTest(path=bad):
                self.write([('demo/SKILL.md', GOOD), (bad, b'x')])
                self.assertEqual(self.inspect()['status'], 'BLOCKED')

    def test_zip_symlink_rejected(self):
        link = zipfile.ZipInfo('demo/link')
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        self.write([('demo/SKILL.md', GOOD), (link, b'../outside')])
        self.assertEqual(self.inspect()['status'], 'BLOCKED')

    def test_credential_names_and_content_never_echoed(self):
        synthetic = 'gh' + 'p_' + 'X' * 36
        for item in [(synthetic, b'x'), ('demo/data', synthetic.encode())]:
            self.write([('demo/SKILL.md', GOOD), item])
            self.assertNotIn(synthetic, json.dumps(self.inspect()))
        self.write([('demo/SKILL.md', GOOD), ('demo/.ssh/note', synthetic.encode())])
        report = self.inspect()
        self.assertEqual(report['files'], 1)
        self.assertNotIn('github-token', json.dumps(report))

    def test_script_review_inside_archive(self):
        self.write([('demo/SKILL.md', GOOD), ('demo/run.js', b'fetch("https://example.invalid")')])
        self.assertEqual(self.inspect(0)['findings'][0]['code'], 'network-access')

    def test_corrupt_trailing_data_and_inconsistent_headers(self):
        self.write([('demo/SKILL.md', GOOD)], zipfile.ZIP_STORED)
        raw = self.path.read_bytes()
        for invalid in [b'not zip', b'', raw[:-1], raw + b'extra', b'prefix' + raw,
                        raw.replace(b'Review.', b'Change!'), raw.replace(b'demo/', b'fake/', 1),
                        raw.replace(b'demo/', b'de\\o/'), raw.replace(b'demo/', b'de\0o/')]:
            self.path.write_bytes(invalid)
            self.assertEqual(self.inspect()['status'], 'BLOCKED')

    def test_limits_and_overstated_or_understated_deflate_sizes(self):
        self.write([('demo/SKILL.md', GOOD), ('demo/huge', b'x' * 1_000_001)])
        self.assertEqual(self.inspect()['status'], 'BLOCKED')
        self.write([('demo/SKILL.md', GOOD + b'x' * 900_000)])
        raw = bytearray(self.path.read_bytes())
        central = raw.index(b'PK\x01\x02')
        for pos in (22, central + 24):
            struct.pack_into('<I', raw, pos, len(GOOD))
        self.path.write_bytes(raw)
        self.assertEqual(self.inspect()['status'], 'BLOCKED')

    def test_zip_parent_depth_and_actual_count_bounded(self):
        self.write([('a/' * 65 + 'demo/SKILL.md', GOOD)])
        self.assertEqual(self.inspect()['status'], 'BLOCKED')
        self.write([('demo/SKILL.md', GOOD)] + [(str(i), '') for i in range(2000)])
        self.assertEqual(self.inspect()['status'], 'BLOCKED')

    def test_exclusions_are_visible_with_or_without_directory_records(self):
        self.write([('demo/SKILL.md', GOOD), ('demo/node_modules/extra.py', b'print(1)')])
        data = self.inspect(0)
        self.assertEqual(data['files'], 1)
        self.assertEqual(data['findings'][0]['code'], 'excluded-directory')

    def test_appledouble_metadata_is_visible_and_strict_rejects_unreadable_content(self):
        header = struct.pack('>II16sH', 0x00051607, 0x00020000, b'Mac OS X', 1)
        valid = header + struct.pack('>III', 9, 38, 32) + bytes(32)
        self.write([('demo/SKILL.md', GOOD), ('demo/._SKILL.md', valid)])
        report = self.inspect(0)
        self.assertEqual(report['files'], 2)
        self.assertEqual(report['findings'][0]['code'], 'appledouble')
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['scan', str(self.path), '--strict']), 1)
        for invalid in [valid[:20], header + struct.pack('>III', 9, 38, 9999), b'not text\0']:
            self.write([('demo/SKILL.md', GOOD), ('demo/._SKILL.md', invalid)])
            self.assertEqual(self.inspect()['findings'][0]['code'], 'decode-error')

    def test_streamed_deflate_and_zip_comments(self):
        class Pipe(io.BytesIO):
            def seek(self, *args):
                raise io.UnsupportedOperation
        stream = Pipe()
        with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_DEFLATED) as z:
            z.comment = b'archive'
            z.writestr('demo/SKILL.md', GOOD)
        self.path.write_bytes(stream.getvalue())
        self.assertEqual(self.inspect(0)['status'], 'PASS')
        self.path.write_bytes(stream.getvalue().replace(b'PK\x07\x08', b'PK\x07\x09'))
        self.assertEqual(self.inspect()['status'], 'BLOCKED')

    def test_member_count_and_local_offsets_are_verified(self):
        self.write([('demo/SKILL.md', GOOD), ('demo/extra', b'two')])
        original = self.path.read_bytes()
        for offset, fmt, value in [(-14, '<HH', (1, 1)), (original.rindex(b'PK\x01\x02')+42, '<I', (0,))]:
            raw = bytearray(original)
            struct.pack_into(fmt, raw, offset, *value)
            self.path.write_bytes(raw)
            self.assertEqual(self.inspect()['status'], 'BLOCKED')
