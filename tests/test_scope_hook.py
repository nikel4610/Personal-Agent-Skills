import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HOOK = Path(__file__).resolve().parents[1] / 'scripts' / 'scope_hook.py'


class ScopeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cwd = self.root / 'approved'
        self.cwd.mkdir()

    def blocked(self, tool, command='', mode='edit', cwd=None, files=()):
        event = dict(hook_event_name='PreToolUse', cwd=str(cwd or self.cwd),
                     tool_name=tool, tool_input={'command': command})
        result = subprocess.run([sys.executable, '-I', '-B', str(HOOK), mode, str(self.cwd), *files],
                                input=json.dumps(event), text=True, capture_output=True, check=True)
        data = json.loads(result.stdout)
        if not data:
            return False
        output = data['hookSpecificOutput']
        self.assertEqual(output['hookEventName'], 'PreToolUse')
        self.assertEqual(output['permissionDecision'], 'deny')
        return True

    def test_same_patch_different_modes(self):
        patch = '*** Begin Patch\n*** Add File: 문서/a.md\n+hello\n*** End Patch'
        self.assertFalse(self.blocked('apply_patch', patch))
        self.assertTrue(self.blocked('apply_patch', patch, 'review'))
        self.assertTrue(self.blocked('apply_patch', patch, cwd=self.root))
        self.assertTrue(self.blocked('apply_patch', patch, 'unknown'))

    def test_all_targets_checked(self):
        for line in ['*** Move to: ../b', '*** Delete File: ../b',
                     r'*** Add File: ..\b', '*** Update File: C:/b',
                     '*** Add File: /b', '*** Add File: a:stream']:
            with self.subTest(line=line):
                patch = '*** Begin Patch\n*** Update File: a\n' + line + '\n*** End Patch'
                self.assertTrue(self.blocked('apply_patch', patch))

    def test_review_and_repeated_events(self):
        for _ in range(2):
            self.assertFalse(self.blocked('Bash', "Get-Content -LiteralPath 'a.md'", 'review'))
            self.assertTrue(self.blocked('Bash', "Get-Content -LiteralPath 'a.md' > b", 'review'))
            self.assertFalse(self.blocked('mcp__codex_apps__notion__notion_fetch', mode='review'))
            self.assertTrue(self.blocked('mcp__codex_apps__notion__notion_update_page', mode='review'))
            self.assertTrue(self.blocked('unknown'))

    def test_update_only_approved_file(self):
        for name in ('main.md', 'copy.md'):
            (self.cwd / name).write_text('old')
        def denied(body, files=('main.md',)):
            patch = '*** Begin Patch\n' + body + '\n*** End Patch'
            return self.blocked('apply_patch', patch, 'update', files=files)

        approved = '*** Update File: main.md\n@@\n-old\n+new'
        self.assertFalse(denied(approved))
        self.assertTrue(denied(approved, ()))
        self.assertTrue(denied(approved.replace('main.md', 'copy.md')))
        self.assertTrue(denied(approved + '\n*** Delete File: copy.md'))
        self.assertTrue(denied('*** Delete File: main.md'))
        self.assertTrue(denied('*** Add File: main.md\n+new'))
        self.assertTrue(denied('*** Update File: main.md\n*** Move to: copy.md'))
        self.assertTrue(denied('*** Update File: missing.md', ('missing.md',)))

    def test_existing_hardlink(self):
        target = self.root / 'outside'
        target.write_text('old')
        try:
            (self.cwd / 'link').hardlink_to(target)
        except PermissionError:
            self.skipTest('Sandbox denied hardlink creation')
        self.assertTrue(self.blocked('apply_patch', '*** Begin Patch\n*** Update File: link\n*** End Patch'))
