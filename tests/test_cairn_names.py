"""Cairn rename phase 5: the skills library names ~/cairn, not the old vault path.

The privacy screen marks the new vault path, and no library file still points an agent or a
script at the old directory. Names kept on purpose (the public quick-capture `vault: context`
value, the CORTEX vault, the Syncthing folder id) stay.
"""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import skills_lib as lib  # noqa: E402

OLD_VAULT = "CONT" + "EXT"
OLD_PATH = re.compile(r"(?:~/|\$HOME/|/home/deanj/)" + OLD_VAULT + r"(?![A-Za-z0-9_])")
TEXT_SUFFIXES = {".md", ".py", ".sh", ".json", ".yml", ".yaml", ".toml", ".txt"}
SKIP_DIRS = {".git", "node_modules", "__pycache__"}


def library_text_files():
    for path in sorted(ROOT.rglob("*")):
        if any(part in SKIP_DIRS for part in path.parts) or not path.is_file():
            continue
        if path.suffix.lower() in TEXT_SUFFIXES or path.name in {"LICENSE", "SOURCE"}:
            yield path


class PrivateMarkerTests(unittest.TestCase):
    def test_privacy_screen_names_the_cairn_path_not_the_old_one(self):
        self.assertIn("~/cairn", lib.PRIVATE_MARKERS)
        self.assertNotIn("~/" + OLD_VAULT, lib.PRIVATE_MARKERS)

    def test_cortex_marker_stays(self):
        self.assertIn("~/CORTEX", lib.PRIVATE_MARKERS)


class OldNameTests(unittest.TestCase):
    def test_no_library_file_names_the_old_vault_path(self):
        hits = []
        for path in library_text_files():
            text = path.read_text(encoding="utf-8", errors="ignore")
            for lineno, line in enumerate(text.splitlines(), 1):
                if OLD_PATH.search(line):
                    hits.append(f"{path.relative_to(ROOT)}:{lineno}: {line.strip()}")
        self.assertEqual(hits, [], "old vault path in:\n" + "\n".join(hits))

    def test_public_context_vault_value_stays(self):
        inbox = (ROOT / "skills" / "inbox-process" / "SKILL.md").read_text()
        self.assertIn("vault: context", inbox)

    def test_syncthing_context_folder_id_stays(self):
        syncthing = (ROOT / "skills" / "syncthing-pair" / "SKILL.md").read_text()
        self.assertIn("| `CONTEXT` | CONTEXT |", syncthing)


if __name__ == "__main__":
    unittest.main()
