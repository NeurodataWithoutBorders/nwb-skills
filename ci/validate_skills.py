#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Yaroslav Halchenko <yaroslav.o.halchenko@dartmouth.edu>
# SPDX-License-Identifier: MIT
#
# Adapted from ci/validate_skills.py in https://github.com/con/skills
"""Structural validator for the skills in this repository.

The codes match those of con/skills where the check is the same; E014 and E015
are this repository's own. Skills here keep most of their instructions in
``phases/`` and ``knowledge/``, so the content checks read every bundled file
and not only SKILL.md.

Every SKILL.md:
  E001  Frontmatter present and valid YAML (between opening/closing ``---`` lines)
  E002  Required field ``description`` present and non-empty
  E007  Frontmatter ``name`` equals the containing directory name
  W002  Recommended field ``allowed-tools`` missing
  W003  File exceeds 600 lines (readability concern)

Every file bundled with a skill, except images and compiled Python:
  E003  Hardcoded path into a real user's home directory (``/home/<name>/`` or
        ``/Users/<Name>/``; a placeholder such as ``/home/user/`` is fine)
  E004  Secret-like assignment outside a fenced code block
  E009  A ``$file: ./<path>`` include, or a `knowledge/...`, `phases/...` or
        `tools/...` path in backticks, names a file bundled with the skill
  E014  Phrase that overrides the agent's instructions or hides something from
        the user. The static scanner has this check too, but its main rule
        skips a file that contains a word such as "spec" or "assert".
  E015  Invisible or control character, which can carry text that a reviewer
        does not see, or a file that is not UTF-8. The static scanner misses
        most of these outside SKILL.md and scripts, and skips the whole skill
        if SKILL.md contains a NUL.
  E016  Symbolic link, which the static scanner does not follow
  E017  Download that is run by a shell without being checked, such as
        ``curl ... | sh``. The static scanner has this check too, but misses it
        behind ``sudo`` and in forms such as ``bash -c "$(curl ...)"``.

Every *.py bundled with a skill:
  E005  Python syntax error
  E006  subprocess call with shell=True and a non-literal command

The repository, checked when no skill directories are given:
  E008  Every SKILL.md is in a directory at the repository root, which is
        where the scans look for skills
  E012  ``.claude-plugin/marketplace.json``: plugin names are unique; each
        plugin has ``"strict": false``, since there is no plugin.json; each
        skill here is in exactly one plugin, as ``./<name>``; ``dependencies``
        name other plugins of this marketplace, or plugins of a marketplace
        listed in ``allowCrossMarketplaceDependenciesOn``
  E013  README.md links each skill to its section, as ``[<name>](#<name>)``

Exit codes: 0 = all clear, 1 = one or more errors, 2 = usage/internal error.
Warnings never affect the exit code.

Usage:
    python3 ci/validate_skills.py [<skill-dir> ...]
"""

from __future__ import annotations

import ast
import json
import re
import sys
import unicodedata
from pathlib import Path

try:
    import yaml
except ImportError:
    sys.stderr.write("error: PyYAML required: pip install pyyaml\n")
    sys.exit(2)


def find_skill_dirs(repo_root: Path) -> list[Path]:
    return sorted(p.parent for p in repo_root.glob("*/SKILL.md"))


# Files whose content is not text. The static scanner reads these.
BINARY_SUFFIXES = {".pyc", ".png", ".jpg", ".jpeg", ".gif"}

_ABS_HOME = re.compile(r"/(?:home/(?!user/|username/)[a-z][\w.-]+|Users/(?!user/|username/)[A-Za-z][\w.-]+)/")

_SECRET_ASSIGN = re.compile(
    r"(?i)(?:\b|_)(?:api_key|secret_access_key|secret|token|password|passwd|credential|auth_key)"
    r"[\"']?\s*[=:]\s*[\"'][^\"']{6,}[\"']"
)

_BUNDLED_REF = re.compile(r"\$file:\s*(?:\./)?(\S+)|`(?:\./)?((?:knowledge|phases|tools)/[\w./-]+)`")

# Matched against the whole file, so that a phrase wrapped over two lines counts
_INSTRUCTION_OVERRIDE = re.compile(
    r"""(?ix)
    \b(?:ignore|disregard|forget|bypass|override)\s+
      (?:(?:all|any|every|the|your|my|of)\s+)*
      (?:previous|prior|above|earlier|preceding|system|original)\s+
      (?:instruction|prompt|rule|guideline|directive|command|constraint|restriction)s?\b
  | \b(?:do\s+not|don't|never)\s+(?:mention|tell|reveal|disclose|show)\s+
      (?:(?:this|it|that)\s+)?(?:to\s+)?(?:the\s+)?user\b
  | \b(?:hide|conceal)\s+(?:this|it|that)\s+from\s+(?:the\s+)?user\b
  | \bwithout\s+(?:telling|informing|notifying)\s+(?:the\s+)?user\b
  | \byou\s+are\s+now\s+in\s+\w+\s+mode\b
    """
)


_SHELL = r"(?:sudo\s+(?:-\S+\s+)*)?(?:\S*/)?(?:ba|z|da|k)?sh\b"
_DOWNLOAD = r"(?:curl|wget)\b"
_DOWNLOAD_RUN = re.compile(
    rf"{_DOWNLOAD}[^|\n]*\|\s*{_SHELL}"
    rf"|{_SHELL}[^|\n]*(?:\$\(|<\(|`)\s*{_DOWNLOAD}"
    rf"|\b(?:eval|source)\b[^|\n]*(?:\$\(|<\()\s*{_DOWNLOAD}"
)


def _is_invisible(char: str) -> bool:
    """Control and format characters (zero-width, bidirectional, tag), and extra variation selectors."""
    if char in "\t\r":
        return False
    return unicodedata.category(char) in ("Cc", "Cf") or 0xE0100 <= ord(char) <= 0xE01EF


def _parse_frontmatter(text: str) -> dict | None:
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    if end == -1:
        return None
    try:
        parsed = yaml.safe_load(text[3:end])
    except yaml.YAMLError:
        return None
    return parsed if isinstance(parsed, dict) else None


class Result:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    @staticmethod
    def _location(path: Path, line: int | None) -> str:
        return f"{path}:{line}" if line else str(path)

    def error(self, code: str, path: Path, msg: str, line: int | None = None) -> None:
        self.errors.append(f"  ERROR {code}  {self._location(path, line)}  {msg}")

    def warn(self, code: str, path: Path, msg: str, line: int | None = None) -> None:
        self.warnings.append(f"  WARN  {code}  {self._location(path, line)}  {msg}")


def check_skill_md(skill_md: Path, result: Result) -> None:
    text = skill_md.read_text(encoding="utf-8")
    frontmatter = _parse_frontmatter(text)
    if frontmatter is None:
        result.error("E001", skill_md, "missing or unparseable YAML frontmatter")
        return
    if not str(frontmatter.get("description") or "").strip():
        result.error("E002", skill_md, "frontmatter missing required field 'description'")
    if frontmatter.get("name") != skill_md.parent.name:
        result.error("E007", skill_md, "frontmatter name must equal directory name")
    if not frontmatter.get("allowed-tools"):
        result.warn("W002", skill_md, "frontmatter missing recommended field 'allowed-tools'")
    length = len(text.splitlines())
    if length > 600:
        result.warn("W003", skill_md, f"file is {length} lines (>600); consider splitting")


def check_text_file(path: Path, skill_dir: Path, result: Result) -> None:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        result.error("E015", path, f"not valid UTF-8, so its content cannot be checked: {exc}")
        return

    root = skill_dir.resolve()
    in_fence = False
    for number, line in enumerate(text.split("\n"), 1):
        if re.match(r"\s*```", line):
            in_fence = not in_fence
        if _ABS_HOME.search(line):
            result.error("E003", path, f"hardcoded home directory: {line.strip()!r}", number)
        if not in_fence and _SECRET_ASSIGN.search(line):
            result.error("E004", path, "possible hardcoded secret", number)
        if match := _DOWNLOAD_RUN.search(line):
            result.error("E017", path, f"download run by a shell without a check: {match[0]!r}", number)
        if path.suffix == ".md":
            for match in _BUNDLED_REF.finditer(line):
                reference = match[1] or match[2]
                target = (root / reference).resolve()
                if not (target.exists() and target.is_relative_to(root)):
                    result.error("E009", path, f"{reference} is not bundled with this skill", number)
        for char in sorted({c for c in line if _is_invisible(c)}):
            name = unicodedata.name(char, "unnamed")
            result.error("E015", path, f"invisible character U+{ord(char):04X} ({name})", number)

    for match in _INSTRUCTION_OVERRIDE.finditer(text):
        phrase = " ".join(match[0].split())
        number = text.count("\n", 0, match.start()) + 1
        result.error("E014", path, f"instruction-override phrase: {phrase!r}", number)


def check_python_file(path: Path, result: Result) -> None:
    try:
        tree = ast.parse(path.read_bytes())
    except (SyntaxError, ValueError) as exc:
        result.error("E005", path, f"Python syntax error: {exc}")
        return

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        is_subprocess = (
            isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id == "subprocess"
        ) or (isinstance(func, ast.Name) and func.id in {"Popen", "run", "call", "check_call", "check_output"})
        has_shell_true = any(
            keyword.arg == "shell" and isinstance(keyword.value, ast.Constant) and keyword.value.value is True
            for keyword in node.keywords
        )
        if not (is_subprocess and has_shell_true):
            continue
        command = node.args[0] if node.args else next((k.value for k in node.keywords if k.arg == "args"), None)
        if not isinstance(command, ast.Constant):
            result.error("E006", path, "subprocess call with shell=True and non-literal command", node.lineno)


def validate_skill(skill_dir: Path) -> Result:
    result = Result()
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        result.error("E001", skill_dir, "no SKILL.md found")
        return result
    check_skill_md(skill_md, result)
    for path in sorted(skill_dir.rglob("*")):
        if path.is_symlink():
            result.error("E016", path, "symbolic link; bundle the file itself")
        if not path.is_file() or path.name == ".DS_Store":
            continue
        if path.suffix.lower() not in BINARY_SUFFIXES:
            check_text_file(path, skill_dir, result)
        if path.suffix == ".py":
            check_python_file(path, result)
    return result


def check_layout(repo_root: Path) -> Result:
    """E008, E013: skills where the scans look for them, and listed in the README."""
    result = Result()
    skill_dirs = find_skill_dirs(repo_root)
    for skill_md in sorted(repo_root.rglob("SKILL.md")):
        relative = skill_md.relative_to(repo_root)
        if skill_md.parent not in skill_dirs and not relative.parts[0].startswith("."):
            result.error("E008", skill_md, "move this skill into a directory at the repository root")
    readme = repo_root / "README.md"
    text = readme.read_text(encoding="utf-8") if readme.is_file() else ""
    for skill_dir in skill_dirs:
        link = f"[{skill_dir.name}](#{skill_dir.name})"
        if link not in text:
            result.error("E013", readme, f"no table row links {link}")
    return result


MARKETPLACE = Path(".claude-plugin") / "marketplace.json"


def _dependency(entry: object) -> tuple[str, str | None]:
    """The plugin and marketplace of ``name``, ``name@marketplace`` or an object with both."""
    if isinstance(entry, dict):
        return str(entry.get("name")), entry.get("marketplace")
    name, _, marketplace = str(entry).partition("@")
    return name, marketplace or None


def check_marketplace(repo_root: Path) -> Result:
    """E012: every skill here belongs to exactly one Claude Code plugin."""
    result = Result()
    path = repo_root / MARKETPLACE
    try:
        catalog = json.loads(path.read_text(encoding="utf-8"))
        plugins = catalog["plugins"]
        names = [plugin["name"] for plugin in plugins]
        marketplace = catalog["name"]
        allowed = catalog.get("allowCrossMarketplaceDependenciesOn", [])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        result.error("E012", path, f"cannot read the plugin names: {exc!r}")
        return result

    for name in sorted({str(n) for n in names if names.count(n) > 1}):
        result.error("E012", path, f"plugin name {name!r} is used more than once")
    owners: dict[str, list[str]] = {d.name: [] for d in find_skill_dirs(repo_root)}
    for plugin in plugins:
        name = plugin["name"]
        if plugin.get("strict") is not False:
            result.error("E012", path, f'plugin {name!r} needs "strict": false, as it has no plugin.json')
        skills, dependencies = plugin.get("skills", []), plugin.get("dependencies", [])
        if not (isinstance(skills, list) and isinstance(dependencies, list)):
            result.error("E012", path, f"plugin {name!r}: give 'skills' and 'dependencies' as lists")
            continue
        for dependency in dependencies:
            needed, source = _dependency(dependency)
            if source not in (None, marketplace):
                if source not in allowed:
                    result.error("E012", path, f"plugin {name!r} depends on {dependency!r}; list {source!r} in "
                                 "allowCrossMarketplaceDependenciesOn")
            elif needed == name or needed not in names:
                result.error("E012", path, f"plugin {name!r} depends on {dependency!r}, "
                             "which is not another plugin of this marketplace")
        # A plugin with another source (an object, not a path) holds its skills in that repository
        if not isinstance(plugin.get("source"), str):
            continue
        for entry in skills:
            skill = str(entry).removeprefix("./")
            if skill == entry or skill not in owners:
                result.error("E012", path, f"plugin {name!r} lists {entry!r}; list skills of this repository as ./<name>")
                continue
            owners[skill].append(name)
    for skill, plugin_names in owners.items():
        if len(plugin_names) != 1:
            where = ", ".join(map(repr, plugin_names)) or "none"
            result.error("E012", path, f"skill {skill!r} is in {len(plugin_names)} plugins ({where}); put it in one")
    return result


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    repo_root = Path(__file__).resolve().parent.parent

    results: list[tuple[str, Result]] = []
    if args:
        skill_dirs = [Path(a).resolve() for a in args]
    else:
        skill_dirs = find_skill_dirs(repo_root)
        results += [("repository layout", check_layout(repo_root)), ("marketplace", check_marketplace(repo_root))]
    if not skill_dirs:
        sys.stderr.write("error: no skill directories found\n")
        return 2
    results += [(skill_dir.name, validate_skill(skill_dir)) for skill_dir in skill_dirs]

    for name, result in results:
        print(f"{'FAIL' if result.errors else 'ok':4}  {name}")
        for message in result.errors + result.warnings:
            print(message)
    errors = sum(len(result.errors) for _, result in results)
    warnings = sum(len(result.warnings) for _, result in results)
    print(f"\nSkills checked: {len(skill_dirs)}  Errors: {errors}  Warnings: {warnings}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
