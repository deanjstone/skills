"""Cairn rename phase 6: the skills library uses the kb names for the shared vault tooling.

The lock is `kb-git.lock`, the sync timer is `kb-sync.timer` and its log is `kb-sync.log`.
No file in the repo still names the pre-rename lock, timer or log.
"""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

OLD_TOOLING = re.compile("vault" + r"-(?:git\.lock|sync\.timer|sync\.log)")
TEXT_SUFFIXES = {".md", ".py", ".sh", ".json", ".yml", ".yaml", ".toml", ".txt"}
SKIP_DIRS = {".git", "node_modules", "__pycache__"}


def text_files():
    for path in sorted(ROOT.rglob("*")):
        if any(part in SKIP_DIRS for part in path.parts) or not path.is_file():
            continue
        if path.suffix.lower() in TEXT_SUFFIXES or path.name in {"LICENSE", "SOURCE"}:
            yield path


class OldToolingNameTests(unittest.TestCase):
    def test_no_repo_file_names_the_old_tooling(self):
        hits = []
        for path in text_files():
            text = path.read_text(encoding="utf-8", errors="ignore")
            for lineno, line in enumerate(text.splitlines(), 1):
                if OLD_TOOLING.search(line):
                    hits.append(f"{path.relative_to(ROOT)}:{lineno}: {line.strip()}")
        self.assertEqual(hits, [], "old tooling name in:\n" + "\n".join(hits))

    def test_inbox_process_takes_the_kb_lock(self):
        inbox = (ROOT / "skills" / "inbox-process" / "SKILL.md").read_text()
        self.assertIn("flock -w 30 ~/.argus/kb-git.lock git -C ~/cairn", inbox)

    def test_health_check_names_the_kb_sync_timer(self):
        health = (ROOT / "skills" / "health-check" / "SKILL.md").read_text()
        self.assertIn("kb-sync.timer", health)

    def test_memorise_names_the_kb_sync_log(self):
        memorise = (ROOT / "skills" / "memorise" / "SKILL.md").read_text()
        self.assertIn("~/.local/state/argus/kb-sync.log", memorise)


if __name__ == "__main__":
    unittest.main()
