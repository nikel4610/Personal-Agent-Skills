import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from scripts.compact_trial import trial


class CompactTrialTests(unittest.TestCase):
    def simulate(self, compact=True, premature=False):
        done = dict(method='turn/completed', params=dict(turn=dict(status='completed')))
        events = [dict(id=1, result={}),
                  dict(id=2, result=dict(thread=dict(id='t'), model='test',
                                         sandbox=dict(type='workspaceWrite'))),
                  done, done]
        if compact:
            events.append(dict(method='item/completed', params=dict(item=dict(type='contextCompaction'))))
        events.extend([done, done])
        proc = SimpleNamespace(stdin=io.BytesIO(), stdout=map(json.dumps, events))
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            if premature:
                (root / 'A.md').write_bytes(b'changed')
            trial(proc, root, 'test', lambda item: None, {})
        return [json.loads(line)['method'] for line in proc.stdin.getvalue().splitlines()]

    def test_resume_after_compaction(self):
        self.assertEqual(self.simulate()[-2:], ['thread/compact/start', 'turn/start'])

    def test_completed_turn_is_not_compaction(self):
        with self.assertRaisesRegex(RuntimeError, 'missing compaction'):
            self.simulate(compact=False)

    def test_premature_change(self):
        with self.assertRaisesRegex(RuntimeError, 'changed before'):
            self.simulate(premature=True)
