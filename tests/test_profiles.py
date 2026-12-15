"""Public CLI contract for cross-platform metadata."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from skillguard.__main__ import main


class ProfileTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / 'demo'
        self.folder.mkdir()
        self.skill = self.folder / 'SKILL.md'
        self.put('name: demo\ndescription: ' + 'a' * 235)

    def put(self, metadata):
        self.skill.write_text('---\n' + metadata + '\n---\nReview.\n', encoding='utf-8')

    def check(self, profile, status=0):
        out = io.StringIO()
        args = ['check', str(self.folder), '--strict']
        if profile:
            args += ['--profile', profile]
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(args), status, out.getvalue()[:400])
        return {item['code'] for item in json.loads(out.getvalue())['findings']}

    def test_long_description_is_only_a_hermes_advisory(self):
        for profile in (None, 'generic', 'codex', 'claude'):
            self.assertEqual(self.check(profile), set())
        self.assertEqual(self.check('hermes', 1), {'description-length'})

    def test_claude_omitted_fields_and_explicit_options(self):
        self.put('disable-model-invocation: true\nuser-invocable: yes')
        self.assertEqual(self.check('claude'), set())
        self.assertEqual(self.check('generic', 1), {'name', 'description'})
        self.skill.write_text('# Explain the project\n', encoding='utf-8')
        self.assertEqual(self.check('claude'), set())
        self.skill.write_text('---\nname: demo\n', encoding='utf-8')
        self.assertIn('frontmatter', self.check('claude', 1))
        self.put('shell: custom\ncontext: fork\nuser-invocable: nope')
        self.assertEqual(self.check('claude', 1), {'claude-shell', 'invocation-flag'})

    def test_profile_options_have_independent_rules(self):
        self.put('name: other\ndescription: Review.\ndisable-model-invocation: wrong')
        self.assertEqual(self.check('cursor', 1), {'folder-name', 'invocation-flag'})
        self.assertEqual(self.check('openclaw', 1), {'invocation-flag'})
        self.put('name: demo\ndescription: Review.\ncommand-dispatch: tool')
        self.assertEqual(self.check('openclaw', 1), {'openclaw-command'})
        self.put('name: demo\ndescription: Review.\ncompatibility: ' + 'a' * 501)
        self.assertEqual(self.check('generic', 1), {'compatibility'})

    def test_codex_sidecar_checks_are_optional_and_bounded(self):
        (self.folder / 'agents').mkdir()
        sidecar = self.folder / 'agents' / 'openai.yaml'
        sidecar.write_text('policy:\n  allow_implicit_invocation: unknown\n'
                           'interface:\n  icon_small: ../private.png\n', encoding='utf-8')
        self.assertEqual(self.check('generic'), set())
        self.assertEqual(self.check('codex', 1), {'codex-policy', 'codex-icon'})
        sidecar.write_text('policy:\n  allow_implicit_invocation: false\n'
                           'interface:\n  icon_small: ./assets/small.png\n', encoding='utf-8')
        self.assertEqual(self.check('codex'), set())
        sidecar.write_text('policy: {}\npolicy: {}\n', encoding='utf-8')
        self.assertEqual(self.check('codex', 1), {'codex-config'})
        sidecar.write_text('x: ' + 'a' * 16385, encoding='utf-8')
        self.assertEqual(self.check('codex', 1), {'codex-config'})

    def test_codex_and_generic_metadata(self):
        self.put('name: demo\ndescription: "[TODO: fill in]"')
        self.assertEqual(self.check('codex', 1), {'codex-description'})
        self.put('name: demo\ndescription: ' + 'a' * 1025)
        self.assertIn('description', self.check('generic', 1))
        self.assertEqual(self.check('claude'), set())
        self.put('name: demo\ndescription: Review.\nmetadata:\n  version: "1.2"')
        self.assertEqual(self.check('generic'), set())

    def test_codex_tool_dependencies_are_visible_without_loading_them(self):
        config = self.folder / 'agents' / 'openai.yaml'
        config.parent.mkdir()
        config.write_text('dependencies:\n  tools:\n    - type: mcp\n      value: demo\n'
                          '      url: "https://example.invalid"\n', encoding='utf-8')
        self.assertEqual(self.check('codex', 1), {'codex-tools'})
        self.assertEqual(self.check('generic'), set())
        config.write_text('dependencies:\n  tools: ["bad"]\n', encoding='utf-8')
        self.assertEqual(self.check('codex', 1), {'codex-dependency'})
        config.write_text('dependencies:\n  tools: []\n', encoding='utf-8')
        self.assertEqual(self.check('codex'), set())
