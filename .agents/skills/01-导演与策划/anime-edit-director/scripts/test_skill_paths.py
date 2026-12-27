"""Check the director's cross-category tools without launching production jobs."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2])]
import skill_paths
import workflow


class SkillPathsTests(unittest.TestCase):
    def test_workflow_targets(self):
        self.assertEqual(skill_paths.PROJECT / ".agents" / "skills", HERE.parents[2])
        for tool, (name, filename) in workflow.TOOLS.items():
            with self.subTest(tool=tool):
                script = skill_paths.skill_dir(name) / "scripts" / filename
                self.assertTrue(script.is_file(), script)

    def test_category_name_is_not_part_of_skill_identity(self):
        with TemporaryDirectory() as folder, patch.object(skill_paths, "SKILLS", Path(folder)):
            base = Path(folder) / "任意分类" / "example"
            base.mkdir(parents=True)
            (base / "SKILL.md").touch()
            self.assertEqual(skill_paths.skill_dir("example"), base)
            duplicate = Path(folder) / "另一分类" / "example"
            duplicate.mkdir(parents=True)
            (duplicate / "SKILL.md").touch()
            with self.assertRaises(ValueError):
                skill_paths.skill_dir("example")

    def test_missing_or_invalid_name(self):
        for name in ("missing-example", "../anime-edit-director", "*"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                skill_paths.skill_dir(name)


if __name__ == "__main__":
    unittest.main()
