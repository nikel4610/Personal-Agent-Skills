from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import manage


class PilotSafetyTests(unittest.TestCase):
    def setUp(self):
        staging_root = manage.ROOT / 'staging'
        staging_root.mkdir(exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix='check-', dir=staging_root)
        self.addCleanup(self.temporary.cleanup)
        self.folder = Path(self.temporary.name)

    def test_round_trip_includes_common_rules_skills_and_licenses(self):
        output = manage.stage(self.folder / 'pilot')
        manage.verify(output)
        common = (manage.ROOT / 'personal-instructions.md').read_text(encoding='utf-8').rstrip()
        self.assertTrue((output / 'AGENTS.md').read_text(encoding='utf-8').startswith(common))
        self.assertEqual({p.parent.name for p in (output / '.agents/skills').glob('*/SKILL.md')},
                         {'cortex-engineering', 'cortex-planning', 'cortex-work-context', 'cortex-source-review', 'cortex-skill-authoring'})
        self.assertTrue((output / 'third_party/pstack/LICENSE').is_file())
        self.assertTrue((output / 'third_party/mattpocock/LICENSE').is_file())

    def test_skill_folder_missing_entry_is_rejected(self):
        skills = self.folder / 'skills'
        valid = skills / 'alpha'
        valid.mkdir(parents=True)
        (valid / 'SKILL.md').write_text('---\nname: alpha\ndescription: Example\n---\n', encoding='utf-8')
        (skills / 'incomplete').mkdir()
        with patch.object(manage, 'ROOT', self.folder):
            with self.assertRaisesRegex(ValueError, 'incomplete.*missing SKILL.md'):
                manage.check()

    def test_template_example_paths_are_not_installed_reference_links(self):
        text = "\n".join(["[first](first.md)", "````md", "```", "[example](missing.md)",
                          "````", "[last](last.md)", "~~~", "[example](missing2.md)", "~~~"])
        self.assertEqual(list(manage.document_links(text)), ['first.md', 'last.md'])

    def test_modified_pilot_is_detected(self):
        output = manage.stage(self.folder / 'pilot')
        target = output / '.agents/skills/cortex-source-review/SKILL.md'
        target.write_text(target.read_text(encoding='utf-8') + '\n변형\n', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'drift'):
            manage.verify(output)

    def test_existing_output_is_preserved(self):
        output = self.folder / 'existing'
        output.mkdir()
        protected = output / 'personal-note.md'
        protected.write_text('사용자 자료', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'overwrite'):
            manage.stage(output)
        self.assertEqual(protected.read_text(encoding='utf-8'), '사용자 자료')
        self.assertEqual(list(output.iterdir()), [protected])

    def test_output_cannot_escape_staging(self):
        outside = manage.ROOT.parent / 'outside-pilot-do-not-create'
        self.assertFalse(outside.exists())
        with self.assertRaisesRegex(ValueError, 'child'):
            manage.stage(outside)
        self.assertFalse(outside.exists())


if __name__ == '__main__':
    unittest.main()
