"""Refuse a skill that could carry hidden or self-running code.

Three rules, each with its own name so an exception can name it:

- bundled-dependency: a folder a package manager fills, such as node_modules, anywhere in the skill.
- run-on-load: a line that runs a command as the skill loads: an inline !`command`, a fenced ```! block,
  or a `hooks:` key in the front matter.
- non-text-file: a file that is not plain UTF-8 text, or has a binary extension.

Pinned commits and content hashes prove a skill is unchanged; they do not prove it was safe.
This module is the gate, and it is a plain rule set: it adds no third-party scanner.
"""

import re
from dataclasses import dataclass

BUNDLED = "bundled-dependency"
RUN_ON_LOAD = "run-on-load"
NON_TEXT = "non-text-file"
RULES = (BUNDLED, RUN_ON_LOAD, NON_TEXT)

BUNDLED_DIRS = frozenset(
    {"node_modules", "bower_components", "jspm_packages", "vendor", "site-packages", ".venv", "venv", "__pycache__"}
)
BINARY_SUFFIXES = frozenset(
    {
        ".exe", ".dll", ".so", ".dylib", ".bin", ".wasm", ".pyc", ".pyo", ".class", ".jar",
        ".zip", ".gz", ".tgz", ".tar", ".bz2", ".xz", ".7z", ".rar", ".png", ".jpg", ".jpeg",
        ".gif", ".webp", ".pdf", ".ico", ".woff", ".woff2", ".ttf", ".otf", ".mp3", ".mp4",
    }
)
INLINE_BANG = re.compile(r"!`[^`\n]*`")
FENCED_BANG = re.compile(r"^\s*```!")
FRONT_MATTER_HOOKS = re.compile(r"^hooks\s*:", re.M)


@dataclass(frozen=True)
class Finding:
    rule: str
    path: str
    line: int
    detail: str

    def render(self):
        where = f"{self.path}:{self.line}" if self.line else self.path
        return f"{self.rule} in {where}: {self.detail}"


def _front_matter(text):
    match = re.match(r"---\r?\n(.*?)\r?\n---", text, re.S)
    return match.group(1) if match else ""


def _scan_text(path, text):
    findings = []
    for number, line in enumerate(text.splitlines(), start=1):
        if INLINE_BANG.search(line):
            findings.append(Finding(RUN_ON_LOAD, path, number, "inline !`command` runs when the skill loads"))
        if FENCED_BANG.match(line):
            findings.append(Finding(RUN_ON_LOAD, path, number, "fenced ```! block runs when the skill loads"))
    if path == "SKILL.md" and FRONT_MATTER_HOOKS.search(_front_matter(text)):
        findings.append(Finding(RUN_ON_LOAD, path, 0, "front matter `hooks:` runs commands on events"))
    return findings


def scan(files):
    """Return the findings for a skill's files, a dict of relative path to bytes."""
    findings = []
    for rel in sorted(files):
        data = files[rel]
        parts = rel.split("/")
        if any(part in BUNDLED_DIRS for part in parts[:-1]):
            findings.append(Finding(BUNDLED, rel, 0, "bundled dependency folder; a package manager fills these"))
        if any(rel.lower().endswith(suffix) for suffix in BINARY_SUFFIXES):
            findings.append(Finding(NON_TEXT, rel, 0, "binary file extension; only plain text is allowed"))
            continue
        if b"\0" in data:
            findings.append(Finding(NON_TEXT, rel, 0, "contains NUL bytes; only plain text is allowed"))
            continue
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            findings.append(Finding(NON_TEXT, rel, 0, "not valid UTF-8; only plain text is allowed"))
            continue
        findings.extend(_scan_text(rel, text))
    return findings


def apply_exceptions(findings, exceptions):
    """Drop findings whose rule has an explicit exception (rule name to reason)."""
    return [f for f in findings if f.rule not in exceptions]


def exception_errors(skill, exceptions):
    """Explain an exception that names an unknown rule or has no reason."""
    errors = []
    for rule, reason in exceptions.items():
        if rule not in RULES:
            errors.append(f"{skill}: safety exception names unknown rule {rule!r}")
        elif not isinstance(reason, str) or not reason.strip():
            errors.append(f"{skill}: safety exception for {rule} needs a reason")
    return errors
