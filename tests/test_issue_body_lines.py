import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILLS = ROOT / "skills"

FORBIDDEN = [
    re.compile(r"\bMode: <?(AFK|HITL)"),
    re.compile(r"\\nMode:"),
    re.compile(r"`Mode:`"),
    re.compile(r"\bWave: "),
    re.compile(r"reason line"),
    re.compile(r"reason in (the|one line of the) body", re.IGNORECASE),
    re.compile(r"reason[^.\n]{0,40}in the body", re.IGNORECASE),
]


def skill_files():
    return sorted(SKILLS.rglob("SKILL.md"))


class IssueBodyLinesTest(unittest.TestCase):
    def test_no_skill_writes_or_asks_for_a_mode_or_wave_body_line(self):
        hits = []
        for path in skill_files():
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                for pattern in FORBIDDEN:
                    if pattern.search(line):
                        hits.append(f"{path.relative_to(ROOT)}:{number}: {line.strip()}")
        self.assertEqual(hits, [])

    def test_todo_files_the_wave_reason_as_the_first_comment(self):
        text = (SKILLS / "todo" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("first comment", text)
        create = text.split("gh issue create", 1)[1].split("```", 1)[0]
        self.assertNotIn("Mode:", create)

    def test_wayfinder_mechanics_files_the_wave_reason_as_the_first_comment(self):
        text = (SKILLS / "wayfinder-mechanics" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("first comment", text)


if __name__ == "__main__":
    unittest.main()
