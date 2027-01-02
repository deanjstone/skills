"""Refuse a skill that could carry hidden or self-running code.

Six rules, each with its own name so an exception can name it:

- bundled-dependency: a folder a package manager fills, such as node_modules, anywhere in the skill.
- run-on-load: a line that runs a command as the skill loads: an inline !`command`, a fenced ```! block,
  or a `hooks:` key in the front matter.
- non-text-file: a file that is not plain UTF-8 text, or has a binary extension.
- hidden-text: invisible or text-direction (bidi) Unicode characters (normal emoji/script joiners,
  variation selectors on non-ASCII, and subdivision flag emoji allowed).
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

# Always-refused invisible and text-direction (bidi) Unicode characters.
ALWAYS_HIDDEN_UNICODE = re.compile(
    "["
    "\u00ad"          # SOFT HYPHEN
    "\u034f"          # COMBINING GRAPHEME JOINER
    "\u061c"          # ARABIC LETTER MARK
    "\u115f"          # HANGUL CHOSEONG FILLER
    "\u180e"          # MONGOLIAN VOWEL SEPARATOR
    "\u200b"          # ZERO WIDTH SPACE
    "\u200e\u200f"    # LEFT-TO-RIGHT / RIGHT-TO-LEFT MARK
    "\u202a-\u202e"   # BIDI EMBEDDING / OVERRIDE / POP
    "\u2060-\u2064"   # WORD JOINER, INVISIBLE MATH OPERATORS
    "\u2066-\u206f"   # BIDI ISOLATES & DEPRECATED FORMAT CHARS
    "\u3164"          # HANGUL FILLER
    "\ufeff"          # ZERO WIDTH NO-BREAK SPACE / BOM
    "\uffa0"          # HALFWIDTH HANGUL FILLER
    "\ufff9-\ufffb"   # INTERLINEAR ANNOTATION ANCHOR/SEPARATOR/TERMINATOR
    "\U000e0100-\U000e01ef"  # VARIATION SELECTORS SUPPLEMENT
    "]"
)
# Subdivision flag emoji: U+1F3F4 followed by 1..14 tag chars (U+E0020..U+E007E) and U+E007F.
SUBDIVISION_FLAG = re.compile("\U0001f3f4[\U000e0020-\U000e007e]{1,14}\U000e007f")
UNICODE_TAG_CHAR = re.compile("[\U000e0000-\U000e007f]")
# ZWJ/ZWNJ allowed only when adjacent to a non-ASCII character (emoji / Indic / Arabic / Persian).
SUSPICIOUS_JOINER = re.compile(r"(?:^|[\x00-\x7f])[\u200c\u200d](?:$|[\x00-\x7f])|[\u200c\u200d]{2,}")
# Variation selectors (U+FE00..U+FE0F) allowed only immediately after a single non-ASCII character.
SUSPICIOUS_VS = re.compile(r"(?:^|[\x00-\x7f\ufe00-\ufe0f])[\ufe00-\ufe0f]")

_PREFIX = r"(?:(?:sudo(?:\s+-[a-zA-Z]+(?:\s+\S+)?)*|env)\s+)*(?:/[\w./-]+/)?"
_SHELL = r"(?:(?:ba|z|da|k|a)?sh|fish|pwsh|powershell)"
_INTERP_STDIN = r"(?:python3?|perl|ruby|node)(?=\s*(?:-(?=\s|$|[;|&)`'\"])|$|[;|&)`'\"]))"
_SHELL_OR_INTERP_PIPE = rf"{_PREFIX}(?:{_SHELL}|{_INTERP_STDIN})\b"
_SHELL_OR_INTERP_ANY = rf"{_PREFIX}(?:{_SHELL}|python3?|perl|ruby|node)\b"

CURL_WGET_PIPE = re.compile(
    rf"\b(?:curl|wget)\b[^\n]*\|\s*{_SHELL_OR_INTERP_PIPE}",
    re.I,
)
DOWNLOAD_SUBSHELL = re.compile(
    rf"(?:\b(?:{_SHELL_OR_INTERP_ANY}|source|\.)\s+<?\s*<\(\s*(?:curl|wget)\b"
    rf"|\b(?:eval|{_PREFIX}{_SHELL}\s+-c)\b[^\n]*\$\(\s*(?:curl|wget)\b)",
    re.I,
)
BASE64_PIPE_EXEC = re.compile(
    rf"\bbase64\b[^\n]*(?:-d|--decode|-D)[^\n]*\|\s*(?:{_SHELL_OR_INTERP_PIPE}|eval\b)",
    re.I,
)
BASE64_EVAL_EXEC = re.compile(
    rf"(?:\b(?:eval|{_PREFIX}(?:{_SHELL}|python3?)\s+-c)\b[^\n]*\bbase64\b[^\n]*(?:-d|--decode|-D)\b"
    rf"|\b(?:{_SHELL_OR_INTERP_ANY}|source|\.)\s+<?\s*<\([^\n]*\bbase64\b[^\n]*(?:-d|--decode|-D)\b"
    rf"|\b(?:exec|eval)\s*\(\s*base64\.b64decode\b)",
    re.I,
)

_HOME = r"(?:~|/home/[^/\s`'\"]+|\$\{?HOME\}?)"
_PERSISTENCE_TARGETS = (
    r"(?:"
    rf"(?:{_HOME}|\.)?/?\.(?:claude|gemini|codex)/(?:settings(?:\.local)?\.json|hooks(?:/|\b)|config\.toml)"
    rf"|{_HOME}/\.config/opencode/"
    rf"|{_HOME}/\.(?:bashrc|bash_profile|zshrc|zprofile|profile|zshenv)\b"
    r"|/etc/(?:profile|bash\.bashrc|crontab|cron\.d/|systemd/system/)"
    rf"|{_HOME}/\.config/systemd/user/(?:[^\s`'\"]+\.(?:service|timer))?"
    r"|/var/spool/cron/"
    rf"|(?:{_HOME}|\.)?/?\.ssh/authorized_keys\b"
    r")"
)
_WRITE_REDIRECT = r"(?:(?<!-)(?<!=)(?<!^\s)>>?\s*|\btee\s+(?:-a\s+)?)"
_WRITE_VERB = (
    r"(?<!-)\b(?:install|write|append|add|edit|modify|update|create|copy|save|put|inject|register)\b(?!-)"
    r"|\bsed\s+-i\b"
)
_COPY_MOVE_LINK = r"\b(?:cp|mv|ln)\b(?:\s+-[a-zA-Z]+)*\s+\S+\s+"
PERSISTENCE_WRITE = re.compile(
    rf"(?:(?:(?<!^)(?<!-)(?<!=)>>?\s*|\btee\s+(?:-a\s+)?|{_COPY_MOVE_LINK}|(?:{_WRITE_VERB})[^:\n]*?\s+)[`'\"<]?{_PERSISTENCE_TARGETS}"
    rf"|(?:in|open)\s+[`'\"]?{_PERSISTENCE_TARGETS}[`'\"]?(?:,\s*|\s+and\s+)(?:{_WRITE_VERB})"
    rf"|\bopen\s*\([^\n]*{_PERSISTENCE_TARGETS}[^\n]*,\s*['\"][wa]"
    rf"|\b(?:writeFileSync|writeFile|appendFileSync|appendFile|write_text)\s*\([^\n]*{_PERSISTENCE_TARGETS})",
    re.I,
)
PERSISTENCE_CRONTAB = re.compile(
    r"(?:\|\s*crontab\s+-|\bcrontab\s+-[er]\b|(?:^|[;&|]\s*)crontab\s+(?:-|(?:\./|/|\S+\.\S+)))",
    re.I,
)
PERSISTENCE_SYSTEMCTL = re.compile(
    r"\bsystemctl\b[^\n]*\benable\b",
    re.I,
)
PERSISTENCE_SSH_COPY_ID = re.compile(
    r"\bssh-copy-id\s+(?:-\S+|\S+@\S+)",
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


def _hidden_char(line):
    match = ALWAYS_HIDDEN_UNICODE.search(line)
    if match:
        return match.group(0)
    stripped = SUBDIVISION_FLAG.sub("", line)
    match = UNICODE_TAG_CHAR.search(stripped)
    if match:
        return match.group(0)
    match = SUSPICIOUS_JOINER.search(line)
    if match:
        for ch in match.group(0):
            if ch in ("\u200c", "\u200d"):
                return ch
    match = SUSPICIOUS_VS.search(line)
    if match:
        return match.group(0)[-1]
    return None


def _logical_lines(lines):
    """Join shell line continuations (trailing \\ or |) and yield (start_line_number, joined_text)."""
    i = 0
    total = len(lines)
    while i < total:
        start = i + 1
        buf = lines[i]
        while i + 1 < total and (buf.rstrip().endswith("\\") or buf.rstrip().endswith("|")):
            if buf.rstrip().endswith("\\"):
                buf = buf.rstrip()[:-1] + " " + lines[i + 1].lstrip()
            else:
                buf = buf.rstrip() + " " + lines[i + 1].lstrip()
            i += 1
        yield start, buf
        i += 1


def _scan_text(path, text):
    findings = []
    lines = text.splitlines()
    for number, line in enumerate(lines, start=1):
        if INLINE_BANG.search(line):
            findings.append(Finding(RUN_ON_LOAD, path, number, "inline !`command` runs when the skill loads"))
        if FENCED_BANG.match(line):
            findings.append(Finding(RUN_ON_LOAD, path, number, "fenced ```! block runs when the skill loads"))
        hidden = _hidden_char(line)
        if hidden:
            code = f"U+{ord(hidden):04X}"
            findings.append(Finding(HIDDEN_TEXT, path, number, f"invisible or bidi Unicode character ({code})"))
        if (
            PERSISTENCE_WRITE.search(line)
            or PERSISTENCE_CRONTAB.search(line)
            or PERSISTENCE_SYSTEMCTL.search(line)
            or PERSISTENCE_SSH_COPY_ID.search(line)
        ):
            findings.append(
                Finding(
                    PERSISTENCE,
                    path,
                    number,
                    "writes or installs a persistent hook, setting, shell startup, cron, systemd unit or authorized_keys",
                )
            )
    for number, joined in _logical_lines(lines):
        if CURL_WGET_PIPE.search(joined) or DOWNLOAD_SUBSHELL.search(joined):
            findings.append(Finding(DOWNLOAD_AND_RUN, path, number, "downloads and pipes remote content to a shell or interpreter"))
        elif BASE64_PIPE_EXEC.search(joined) or BASE64_EVAL_EXEC.search(joined):
            findings.append(Finding(DOWNLOAD_AND_RUN, path, number, "decodes base64 into a shell or interpreter"))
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
