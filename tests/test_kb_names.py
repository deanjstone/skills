"""Cairn rename phase 6: the skills library uses the kb names for the shared vault tooling.

The lock is `kb-git.lock` (a link to `vault-git.lock` on both hosts, step 1). The sync timer is
`kb-sync.timer`. Until step 3 a health check may name both timers, so the old name is kept only
on that line and only beside the new one.
"""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

OLD_LOCK = re.compile(r"vault-git\.lock")
OLD_SYNC_UNIT = re.compile(r"vault-sync\.timer")
TEXT_SUFFIXES = {".md", ".py", ".sh", ".json", ".yml", ".yaml", ".toml", ".txt"}
SKIP_DIRS = {".git", "node_modules", "__pycache__"}


def library_text_files():
    for path in sorted(ROOT.rglob("*")):
        if any(part in SKIP_DIRS for part in path.parts) or not path.is_file():
            continue
        if path.suffix.lower() in TEXT_SUFFIXES or path.name in {"LICENSE", "SOURCE"}:
            if path.relative_to(ROOT).parts[0] == "tests":
                continue
            yield path


class KbLockTests(unittest.TestCase):
    def test_no_library_file_names_the_old_lock(self):
        hits = []
        for path in library_text_files():
            text = path.read_text(encoding="utf-8", errors="ignore")
            for lineno, line in enumerate(text.splitlines(), 1):
                if OLD_LOCK.search(line):
                    hits.append(f"{path.relative_to(ROOT)}:{lineno}: {line.strip()}")
        self.assertEqual(hits, [], "old lock name in:\n" + "\n".join(hits))

    def test_inbox_process_takes_the_kb_lock(self):
        inbox = (ROOT / "skills" / "inbox-process" / "SKILL.md").read_text()
        self.assertIn("flock -w 30 ~/.argus/kb-git.lock git -C ~/cairn", inbox)


class KbSyncUnitTests(unittest.TestCase):
    def test_health_check_names_the_kb_sync_timer_beside_the_old_one(self):
        health = (ROOT / "skills" / "health-check" / "SKILL.md").read_text()
        self.assertIn("kb-sync.timer vault-sync.timer", health)

    def test_only_the_health_check_line_names_the_old_sync_timer(self):
        hits = []
        for path in library_text_files():
            text = path.read_text(encoding="utf-8", errors="ignore")
            for lineno, line in enumerate(text.splitlines(), 1):
                if OLD_SYNC_UNIT.search(line) and "kb-sync.timer" not in line:
                    hits.append(f"{path.relative_to(ROOT)}:{lineno}: {line.strip()}")
        self.assertEqual(hits, [], "old sync timer name without the kb name in:\n" + "\n".join(hits))


if __name__ == "__main__":
    unittest.main()
