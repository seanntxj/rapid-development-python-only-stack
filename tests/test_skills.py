import json
import unittest

from scripts import skills


class SkillsTests(unittest.TestCase):
    def test_every_pinned_skill_is_vendored_with_its_licence(self):
        lock = json.loads(skills.LOCK.read_text())
        for repo, entry in lock.items():
            self.assertRegex(entry["commit"], r"^[0-9a-f]{40}$", repo)
            for skill_id in entry["skills"]:
                with self.subTest(skill_id):
                    self.assertTrue((skills.SKILLS / skill_id / "SKILL.md").is_file())
                    self.assertTrue((skills.SKILLS / skill_id / "LICENSE").is_file())

    def test_claude_code_path_links_to_the_shared_skills(self):
        self.assertEqual((skills.ROOT / ".claude" / "skills").resolve(), skills.SKILLS.resolve())
