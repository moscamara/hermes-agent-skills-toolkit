"""Portable packaging contract, using inert bytes instead of executing fixtures."""
import hashlib
import io
import unittest
import zipfile

from scripts import verify_distribution as verifier


class PortableTests(unittest.TestCase):
    def setUp(self):
        self.files = {'skillguard/__init__.py': b'# example',
                      'skillguard/__main__.py': b'# example',
                      'LICENSE': b'Project license', 'tests/test.py': b'not part of the app'}
        self.buffer = io.BytesIO()
        with zipfile.ZipFile(self.buffer, 'w') as package:
            package.writestr('yaml/__init__.py', b'# fixture')
            package.writestr('yaml/safe.py', b'# fixture')
            package.writestr('yaml/_yaml.so', b'native')
            package.writestr('pyyaml-6.0.4.dist-info/licenses/LICENSE', b'Component license')
            package.writestr('something.pth', b'never include')
        self.wheel = self.buffer.getvalue()
        self.digest = hashlib.sha256(self.wheel).hexdigest()

    def test_portable_includes_python_and_both_licenses_only(self):
        app = verifier.portable_bytes(self.files, self.wheel, {self.digest})
        self.assertEqual(app, verifier.portable_bytes(self.files, self.wheel, {self.digest}))
        with zipfile.ZipFile(io.BytesIO(app)) as z:
            self.assertEqual(set(z.namelist()), {'__main__.py', 'skillguard/__init__.py',
                             'skillguard/__main__.py', 'LICENSE', 'yaml/__init__.py',
                             'yaml/safe.py', 'LICENSE-PyYAML'})
            self.assertEqual(z.read('LICENSE-PyYAML'), b'Component license')

    def test_portable_does_not_accept_unlocked_runtime(self):
        with self.assertRaises(RuntimeError):
            verifier.portable_bytes(self.files, self.wheel, {'0' * 64})

    def test_mac_kit_is_reproducible_executable_and_excludes_private_outputs(self):
        sources = {**self.files, 'macos/SkillGuard.command': b'launcher', 'macos/menu.py': b'menu',
                   'macos/SkillGuard-local.html': b'private', 'docs/START_TH.md': b'guide',
                   'docs/PROFILES.md': b'profiles'}
        app = verifier.portable_bytes(sources, self.wheel, {self.digest})
        package = verifier.mac_kit_bytes(sources, app)
        self.assertEqual(package, verifier.mac_kit_bytes(sources, app))
        with zipfile.ZipFile(io.BytesIO(package)) as z:
            prefix = 'SkillGuard-Mac/'
            names = {'SkillGuard.command', 'menu.py', 'skillguard.pyz', 'START_TH.md', 'PROFILES.md',
                     'LICENSE', 'examples/demo.zip', 'examples/demo-update.zip', 'SHA256SUMS.txt'}
            self.assertEqual(sorted(z.namelist()), sorted(prefix + n for n in names))
            self.assertEqual(z.read(prefix + 'skillguard.pyz'), app)
            self.assertEqual(z.getinfo(prefix + 'SkillGuard.command').external_attr >> 16, 0o100755)
            self.assertEqual(z.getinfo(prefix + 'menu.py').external_attr >> 16, 0o100644)
            sums = z.read(prefix + 'SHA256SUMS.txt').decode('ascii').splitlines()
            self.assertEqual(sums, [hashlib.sha256(z.read(prefix + n)).hexdigest() + '  ' + n
                                    for n in sorted(names - {'SHA256SUMS.txt'})])
            for example in ['demo.zip', 'demo-update.zip']:
                with zipfile.ZipFile(io.BytesIO(z.read(prefix + 'examples/' + example))) as demo:
                    self.assertEqual(demo.namelist(), ['demo/SKILL.md'])
                    self.assertEqual(b'allowed-tools' in demo.read('demo/SKILL.md'), 'update' in example)
