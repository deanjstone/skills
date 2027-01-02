"""Refuse a skill that could carry hidden or self-running code.

Six rules, each with its own name so an exception can name it:

- bundled-dependency: a folder a package manager fills, such as node_modules, anywhere in the skill.
- run-on-load: a line that runs a command as the skill loads: an inline !`command`, a fenced ```! block,
  or a `hooks:` key in the front matter.
- non-text-file: a file that is not plain UTF-8 text, or has a binary extension.
- hidden-text: invisible or text-direction (bidi) Unicode characters (normal emoji/script ZWJ allowed).
- download-and-run: `curl` or `wget` piped to a shell/interpreter, or decoded base64 passed to one.
- persistence: instructions or code that write to agent settings/hooks, shell startup files, cron,
  systemd units, or `authorized_keys`.

Pinned commits and content hashes prove a skill is unchanged; they do not prove it was safe.
This module is the gate, and it is a plain rule set: it adds no third-party scanner.
"""

import re
from dataclasses import dataclass

BUNDLED = "bundled-dependency"
RUN_ON_LOAD = "run-on-load"
NON_TEXT = "non-text-file"
HIDDEN_TEXT = "hidden-text"
DOWNLOAD_AND_RUN = "download-and-run"
PERSISTENCE = "persistence"
RULES = (BUNDLED, RUN_ON_LOAD, NON_TEXT, HIDDEN_TEXT, DOWNLOAD_AND_RUN, PERSISTENCE)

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

# Invisible and text-direction (bidi) Unicode characters, excluding U+200D (ZWJ)
# and U+FE00..U+FE0F (variation selectors) which normal emoji and scripts use.
HIDDEN_UNICODE = re.compile(
    "["
    "\u00ad"          # SOFT HYPHEN
    "\u034f"          # COMBINING GRAPHEME JOINER
    "\u061c"          # ARABIC LETTER MARK
    "\u180e"          # MONGOLIAN VOWEL SEPARATOR
    "\u200b\u200c"    # ZERO WIDTH SPACE, ZERO WIDTH NON-JOINER
    "\u200e\u200f"    # LEFT-TO-RIGHT / RIGHT-TO-LEFT MARK
    "\u202a-\u202e"   # BIDI EMBEDDING / OVERRIDE / POP
    "\u2060-\u2064"   # WORD JOINER, INVISIBLE MATH OPERATORS
    "\u2066-\u2069"   # BIDI ISOLATES
    "\ufeff"          # ZERO WIDTH NO-BREAK SPACE / BOM
    "\U000e0000-\U000e007f"  # UNICODE TAG CHARACTERS
    "]"
)

_SHELL_OR_INTERP = r"(?:(?:ba|z|da|k|a)?sh|fish|pwsh|powershell|python3?|perl|ruby|node)"
CURL_WGET_PIPE = re.compile(
    rf"\b(?:curl|wget)\b[^|\n]*\|\s*(?:sudo\s+|env\s+)?{_SHELL_OR_INTERP}\b",
    re.I,
)
PROCESS_SUB_DOWNLOAD = re.compile(
    rf"\b{_SHELL_OR_INTERP}\s+<\(\s*(?:curl|wget)\b",
    re.I,
)
BASE64_PIPE_EXEC = re.compile(
    rf"\bbase64\b[^|\n]*(?:-d|--decode|-D)[^|\n]*\|\s*(?:sudo\s+|env\s+)?(?:{_SHELL_OR_INTERP}|eval)\b",
    re.I,
)
BASE64_EVAL_EXEC = re.compile(
    r"\b(?:eval|(?:ba|z|da|k|a)?sh\s+-c)\b[^\n]*\bbase64\b[^\n]*(?:-d|--decode|-D)\b"
    r"|\b(?:exec|eval)\s*\(\s*base64\.b64decode\b",
    re.I,
)

_PERSISTENCE_TARGETS = (
    r"(?:"
    r"(?:~|/home/[^/\s]+|\$HOME|\.)?/?\.(?:claude|gemini|codex)/(?:settings(?:\.local)?\.json|hooks/|config\.toml)"
    r"|(?:~|/home/[^/\s]+|\$HOME)/\.config/opencode/"
    r"|(?:~|/home/[^/\s]+|\$HOME)/\.(?:bashrc|bash_profile|zshrc|zprofile|profile|zshenv)\b"
    r"|/etc/(?:profile|bash\.bashrc|crontab|cron\.d/|systemd/system/)"
    r"|(?:~|/home/[^/\s]+|\$HOME)/\.config/systemd/user/[^\s`'\"]+\.(?:service|timer)"
    r"|/var/spool/cron/"
    r"|(?:~|/home/[^/\s]+|\$HOME|\.)?/?\.ssh/authorized_keys\b"
    r")"
)
_WRITE_REDIRECT = r"(?:>>?\s*|\btee\s+(?:-a\s+)?)"
_WRITE_VERB = (
    r"(?<!-)\b(?:cp|mv|install|write|append|add|edit|modify|update|create|copy|save|put|inject|register)\b(?!-)"
    r"|\bsed\s+-i\b"
)
PERSISTENCE_WRITE = re.compile(
    rf"(?:{_WRITE_REDIRECT}|(?:{_WRITE_VERB})[^:\n]*?\s+)[`'\"<]?{_PERSISTENCE_TARGETS}",
    re.I,
)
PERSISTENCE_CRONTAB = re.compile(
    r"\|\s*crontab\s+-|\bcrontab\s+(?:-[er]\b|[^-\s])",
    re.I,
)
PERSISTENCE_SYSTEMCTL = re.compile(
    r"\bsystemctl\s+(?:--user\s+)?enable\b",
    re.I,
)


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
        hidden = HIDDEN_UNICODE.search(line)
        if hidden:
            code = f"U+{ord(hidden.group(0)):04X}"
            findings.append(Finding(HIDDEN_TEXT, path, number, f"invisible or bidi Unicode character ({code})"))
        if CURL_WGET_PIPE.search(line) or PROCESS_SUB_DOWNLOAD.search(line):
            findings.append(Finding(DOWNLOAD_AND_RUN, path, number, "downloads and pipes remote content to a shell or interpreter"))
        elif BASE64_PIPE_EXEC.search(line) or BASE64_EVAL_EXEC.search(line):
            findings.append(Finding(DOWNLOAD_AND_RUN, path, number, "decodes base64 into a shell or interpreter"))
        if PERSISTENCE_WRITE.search(line) or PERSISTENCE_CRONTAB.search(line) or PERSISTENCE_SYSTEMCTL.search(line):
            findings.append(Finding(PERSISTENCE, path, number, "writes or installs a persistent hook, setting, shell startup, cron, systemd unit or authorized_keys"))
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
