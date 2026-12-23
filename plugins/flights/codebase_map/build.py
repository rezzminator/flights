"""The folder lines: ponytail's codebase map, ported from its hooks/ponytail-map.js (buildMap, namesIn) to stdlib Python;
render.py makes the map text of them.

Ported from ponytail @ 96608e078b2d5ea607c5c3b8b5a54d1c1fba6846, MIT License, Copyright (c) 2026 DietrichGebert; the
notice is in the plugin's THIRD_PARTY_NOTICES.md. The port keeps its behaviour: the top-level functions, classes and
exports of the tracked source files, one line per folder, inside a 2000-character budget, shared code first. Each JS
regex is rewritten so Python matches what V8 does: ASCII \\w, JS's \\s and trim set, and multiline ^ after \\r, \\u2028
and \\u2029 too.

Beyond the port: a language ponytail does not list is read through the plugin's language_kit, its files filling what is
left of MAX_FILES after ponytail's own, so that theirs are the ones ponytail would take.
"""

from __future__ import annotations

import itertools
import os
import posixpath
import re
import stat

import language_kit

from . import repo
from .render import folder_of, full_map

# A background build's own bound for the git command it runs.
BUILD_TIMEOUT = 120.0
MAX_FILES = 4000
# JS reads each file whole and keeps its first 65536 UTF-16 code units; this many bytes always hold them.
READ_BYTES = 65536 * 4
# JS's \s and String.prototype.trim set: its WhiteSpace and LineTerminator code points.
JS_SPACE = "\t\n\v\f\r                  　﻿"
_S = f"[{JS_SPACE}]"
# JS's multiline ^: the start, or after any LineTerminator (Python's re.M ^ follows \n only).
_BOL = "(?:^|(?<=[\r  ]))"


def _js(pattern: str, flags: int = 0) -> re.Pattern:
    """A JS regex literal's source compiled to match as V8 does: \\s as JS's set, ASCII \\w, a leading ^ as JS's."""
    if flags & re.M and pattern.startswith("^"):
        pattern = _BOL + pattern[1:]
    return re.compile(pattern.replace(r"\s", _S), flags | re.A)


SRC = _js(r"\.(py|js|jsx|mjs|cjs|ts|tsx|go|rs|rb)\Z")
SKIP_DIR = _js(r"(^|/)(node_modules|\.git|dist|build|out|vendor|venv|\.venv|__pycache__|coverage|\.next|target|migrations|versions|fixtures|tests?|__tests__|spec)(/|\Z)")
SKIP_FILE = _js(r"(^|/)(test_[^/]*|[^/]*(_test|\.test|\.spec|\.gen|\.min|\.d)\.[a-z]+)\Z")
NAME = _js(r"^(?:type\s+)?(?:[\w$]+\s+as\s+)?([A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)?)\Z")
# A guard for text that reaches a prompt: letters of any script, a blank and these marks; no quote, control or line break.
SAFE_PATH = re.compile(r"^[\w\u0300-\u036f.@+$()\[\]/# -]+\Z")  # macOS may hold an umlaut as letter and mark
# The same guard for a name a kit's pattern chose, and the word by which a language marks a definition as not for others.
SAFE_NAME = re.compile(r"[\w$][\w$.:?!-]{0,79}\Z")
PRIVATE = re.compile(r"(?<![\w$])(?:private|fileprivate)(?![\w$])")
SHARED = _js(r"(util|helper|lib|common|shared|service|component|hook|core|model|schema|api)", re.I)

_M = re.M
PATTERNS = {
    "py": [_js(r"^(?:async\s+)?def\s+([A-Za-z]\w*)", _M), _js(r"^class\s+([A-Za-z]\w*)", _M)],
    "js": [_js(r"^export\s+(?:default\s+)?(?:async\s+)?(?:function\*?|class|const|let|var|interface|type|enum)\s+([A-Za-z_$][\w$]*)", _M),
           _js(r"^export\s*\{([^}]*)\}", _M)],
    "go": [_js(r"^func\s+(?:\([^)]*\)\s*)?([A-Z]\w*)", _M), _js(r"^type\s+([A-Z]\w*)", _M)],
    "rs": [_js(r"^pub\s+(?:async\s+)?(?:fn|struct|enum|trait|type)\s+(\w+)", _M)],
    "rb": [_js(r"^\s*(?:def|class|module)\s+([A-Za-z][\w.]*)", _M)],
}
LANG = {"py": "py", "js": "js", "jsx": "js", "mjs": "js", "cjs": "js", "ts": "js", "tsx": "js", "go": "go", "rs": "rs",
        "rb": "rb"}

# Approximates JS localeCompare (ICU, en-US) on ASCII (a letter beyond it sorts after): primary weights in this order, a letter's
# cases sharing one, then lowercase before uppercase; other locales' tailorings are not emulated.
_COLLATION = " _-.()[]@/#+$0123456789abcdefghijklmnopqrstuvwxyz"


def _collation_key(path: str) -> tuple[tuple[int, ...], tuple[int, ...]]:
    def weight(char: str) -> int:
        at = _COLLATION.find(char)
        return at if at >= 0 else len(_COLLATION) + ord(char)  # a letter beyond ASCII, after every other

    try:
        weights = tuple(map(_COLLATION.index, path.lower()))
    except ValueError:
        weights = tuple(weight(c.lower()[0]) for c in path)
    return weights, tuple(int(c.isupper()) for c in path)


def _extname(path: str) -> str:
    """Node's path.extname without its dot: '' when the basename's only dot leads it."""
    base = posixpath.basename(path)
    dot = base.rfind(".")
    return base[dot + 1:] if dot > 0 else ""


def names_in(path: str, text: str) -> list[str]:
    """namesIn: the names the path's language patterns find, in pattern order, no `_` name, no duplicate."""
    names: list[str] = []
    for pattern in PATTERNS.get(LANG.get(_extname(path), ""), []):
        for match in pattern.finditer(text):
            for part in match.group(1).split(","):
                found = NAME.match(part.strip(JS_SPACE))
                name = found.group(1) if found else ""
                if name and not name.startswith("_") and name not in names:
                    names.append(name)
    return names


def _read(full: str) -> str | None:
    """The file's first 65536 UTF-16 code units, as JS slices them; None for anything but a regular file."""
    try:
        if not stat.S_ISREG(os.lstat(full).st_mode):
            return None
        with open(full, "rb") as handle:
            data = handle.read(READ_BYTES)
    except OSError:
        return None
    text = data.decode("utf-8", "replace")
    if len(text) <= 65536 // 2:
        return text
    return text.encode("utf-16-le", "surrogatepass")[:65536 * 2].decode("utf-16-le", "surrogatepass")


def defined(languages: language_kit.Languages, path: str, text: str) -> list[str]:
    """The types of a door's file and the functions outside every type, in the order of their lines; nothing from inside
    a function, no name its own first line marks as private, no `_` name, no duplicate."""
    lines = text.replace("\r\n", "\n").split("\n")
    found = languages.definitions(path, lines)
    types = [one for one in found if one.kind == "type"]
    names: list[str] = []
    for one in found:
        is_method = one.kind == "function" and any(t.first <= one.line <= t.last and t.line != one.line for t in types)
        if one.kind == "value" or one.local or is_method or PRIVATE.search(lines[one.first].partition(one.name)[0]):
            continue
        if SAFE_NAME.match(one.name) and not one.name.startswith("_") and one.name not in names:
            names.append(one.name)
    return names


def source_files(paths: list[str], languages: language_kit.Languages | None = None) -> list[str]:
    """buildMap's file list: safe source paths, no test, generated or vendored one, cut at MAX_FILES, shared first."""
    safe = [p for p in paths if SAFE_PATH.match(p) and not SKIP_DIR.search(p) and not SKIP_FILE.search(p)]
    kept = [p for p in safe if SRC.search(p)][:MAX_FILES]
    if languages:
        others = (p for p in safe if not SRC.search(p) and languages.is_code(p)
                  and not languages.is_test(p) and not languages.is_generated(p))
        kept += itertools.islice(others, MAX_FILES - len(kept))
    return sorted(kept, key=lambda p: (not SHARED.search(p), _collation_key(p)))


def folder_lines(top: str, paths: list[str]) -> list[tuple[str, str]]:
    """buildMap's folder lines over paths relative to top, before its budget: (folder, line) in its order, the folder as
    folder_of names it."""
    # Per folder, the names of each file of a listed language and of each other one: what the first gave a folder stays.
    folders: dict[str, tuple[list[list[str]], list[list[str]]]] = {}
    places: dict[str, tuple[bool, int]] = {}  # a folder stands where its first listed file puts it
    languages = language_kit.Languages(top)
    for at, path in enumerate(source_files(paths, languages)):
        text = _read(os.path.join(top, path))
        if text is None:
            continue
        other = not SRC.search(path)
        if not other:
            names = names_in(path, text)
        else:
            names = [] if languages.is_generated(path, text[:2000]) else defined(languages, path, text)
        if names:
            folder = folder_of(path)
            folders.setdefault(folder, ([], []))[other].append(names)
            places[folder] = min(places.get(folder, (other, at)), (other, at))
    lines: list[tuple[str, str]] = []
    for folder in sorted(folders, key=lambda folder: places[folder][1]):
        # The first exports say what a file is; in a folder of many files one name each.
        names = list(dict.fromkeys(n for group in folders[folder] for file_names in group
                                   for n in file_names[:1 if len(group) > 8 else 3]))
        lines.append((folder, f"{folder}/: {', '.join(names[:30])}{', ...' if len(names) > 30 else ''}"))
    return lines


def build_map(top: str, paths: list[str]) -> str:
    """buildMap over paths relative to top: the header and one line per folder, '' when no file names anything."""
    return full_map(folder_lines(top, paths))


def map_lines(top: str, env: dict[str, str]) -> list[tuple[str, str]]:
    """The folder lines of the repository at top, from the paths git tracks, cut at MAX_FILES * 5 as ponytail cuts them."""
    return folder_lines(top, repo.tracked_paths(top, env, BUILD_TIMEOUT)[:MAX_FILES * 5])
