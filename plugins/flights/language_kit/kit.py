"""One kit: a JSON file's fields checked and compiled, the time a project's kit may take, the score that proves it."""
import contextlib
import hashlib
import json
import os
import re
import signal
import stat
import threading
import time

KINDS = ("type", "function", "value")
BODIES = ("indent", "bracket", "end", "any")
JOINS = ("nothing", "deeper", "any")
CHECKED_NAME = re.compile(r"(?=.{1,24}$)[A-Za-z][\w+#.-]*(?: [\w+#.-]+){0,2}", re.A)  # with the endings, what of a kit reaches a prompt
ENDING = re.compile(r"\.[A-Za-z0-9_+-]{1,20}")
MOST_BYTES, MOST_PATTERNS, MOST_PATTERN = 64_000, 80, 1_200
SECONDS = 2.0  # of processor time a project's kit may take over one file
# What it may take without being slow, for a path and for a line of text; past MOST_LATE seconds over that in all it is.
A_PATH, A_LINE, MOST_LATE = .001, .0002, 5.0
FIELDS = {"language", "endings", "comments", "strings", "definitions", "outlined", "above", "control", "body", "ends",
          "joins", "continues", "tests", "generated", "score", "not_code"}
CONTINUES = r"[{)\]}.&|?:+*/=<>,-]"  # what a line that goes on with the statement above may start with, in every language
# The bar a kit is held to on files it was not written from; `false` is the most it may list that is no definition.
BAR = {"found": .95, "whole": .90, "false": .05, "tests": .95}


class KitError(ValueError):
    """A kit cannot be used; the message holds nothing of what a project wrote, so that it may stand in an answer."""


def share(part, whole):
    return part / whole if whole else 1.0


def reaches(score):
    """What a part's score lacks to the bar, as text; [] when it reaches it."""
    said = []
    for name, bar in BAR.items():
        got = share(*score[name]) if name != "false" or score[name][1] else 0.0
        if got > bar if name == "false" else got < bar:
            said.append(f"{name} {got:.1%}, needs at {'most' if name == 'false' else 'least'} {bar:.0%}")
    return said


def content(raw):
    """The checksum of all a kit says but its score."""
    said = json.dumps({key: value for key, value in raw.items() if key != "score"}, sort_keys=True, ensure_ascii=True)
    return hashlib.sha256(said.encode()).hexdigest()


class Kit:
    def __init__(self, raw, file, is_project):
        self.raw, self.file, self.is_project = raw, file, is_project
        self.late = 0.0  # seconds a project's kit took over what its work may take
        _check(isinstance(raw, dict), "it is no JSON object")
        _check(set(raw) <= FIELDS, "it has an unknown field" + _safe(set(raw) - FIELDS))
        self.language = raw.get("language")
        _check(isinstance(self.language, str) and CHECKED_NAME.fullmatch(self.language), "`language` is no name of 1 to 24 plain characters")
        self.endings = raw.get("endings")
        _check(_texts(self.endings) and len(self.endings) <= 20 and all(ENDING.fullmatch(one) for one in self.endings),
               "`endings` is no list of file endings, each with its dot")
        self.not_code = "not_code" in raw
        if self.not_code:
            _check(isinstance(raw["not_code"], str) and raw["not_code"].strip(), "`not_code` gives no reason")
            _check(set(raw) == {"language", "endings", "not_code"}, "a kit with `not_code` has `language` and `endings` beside it, nothing else")
            return
        for field in ("definitions", "body", "comments", "strings", "tests", "control"):
            _check(field in raw, f"`{field}` is missing")
        self.body, self.joins = raw["body"], raw.get("joins", "nothing")
        _check(self.body in BODIES, f"`body` is none of {', '.join(BODIES)}")
        _check(self.joins in JOINS, f"`joins` is none of {', '.join(JOINS)}")
        for field in ("comments", "strings", "tests", "control", "outlined", "above", "continues"):
            _check(_texts(raw.get(field, [])), f"`{field}` is no list of texts")
        _check(isinstance(raw.get("ends", ""), str), "`ends` is no text")
        generated = raw.get("generated", {})
        _check(isinstance(generated, dict) and set(generated) <= {"paths", "heads"} and all(map(_texts, generated.values())),
               "`generated` is no object of `paths` and `heads`, each a list of texts")
        rows = raw["definitions"]
        _check(isinstance(rows, list) and 0 < len(rows) <= MOST_PATTERNS, f"`definitions` is no list of 1 to {MOST_PATTERNS} entries")
        for at, row in enumerate(rows):
            _check(isinstance(row, dict) and {"kind", "pattern"} <= set(row) <= {"kind", "pattern", "inside"}
                   and all(isinstance(value, str) for value in row.values()) and row["kind"] in KINDS,
                   f"definitions[{at}] is no object of `kind` ({', '.join(KINDS)}), `pattern` and, if need be, `inside`")

    def _compiled(self):
        """Compiles every pattern; __getattr__ asks for it at the first use: inside the time a project's kit has, and not at all
        for a kit only counted by its endings."""
        raw = self.raw
        self.control = frozenset(raw.get("control", ()))
        self.definitions = []
        for at, row in enumerate(raw.get("definitions", ())):
            pattern = _pattern(row["pattern"], f"definitions[{at}].pattern")
            _check("name" in pattern.groupindex, f"definitions[{at}].pattern has no group (?P<name>…)")
            self.definitions.append((row["kind"], pattern, _pattern(row["inside"], f"definitions[{at}].inside") if "inside" in row else None))
        self.outlined = _patterns(raw, "outlined")
        self.above = _patterns(raw, "above")
        self.tests = _patterns(raw, "tests")
        generated = raw.get("generated", {})
        self.generated_paths, self.generated_heads = _patterns(generated, "paths"), _patterns(generated, "heads")
        self.continues = _pattern("|".join([CONTINUES, *(f"(?:{one})" for one in raw.get("continues", []))]), "`continues`")
        self.ends = _pattern(raw.get("ends", r"end\b"), "`ends`")
        for field in ("strings", "comments"):
            for one in _patterns(raw, field):
                _check(one.groups == len(one.groupindex), f"`{field}` has a numbered group: write (?:…), or (?P<tag>…) and (?P=tag)")
                _check(one.match("") is None, f"`{field}` has a pattern that matches nothing at all")
        strings, comments = ("|".join(f"(?:{one})" for one in raw.get(field, ())) or r"(?!)" for field in ("strings", "comments"))
        self.marks = _pattern(f"(?P<a_string>{strings})|{comments}", "`strings` with `comments`")
        self.is_compiled = True

    def __getattr__(self, name):
        # Reached only for a field not set yet: a kit not compiled so far.
        if name.startswith("__") or name == "is_compiled" or self.__dict__.get("is_compiled") or "raw" not in self.__dict__:
            raise AttributeError(name)
        self._compiled()
        return getattr(self, name)

    def unproven(self):
        """Why the kit may not be used yet; "" for a proven one, and for one that says its files are no code."""
        score = self.raw.get("score")
        if self.not_code:
            return ""
        if not isinstance(score, dict):
            return "it is not proven, it carries no score"
        if score.get("content") != content(self.raw):
            return "it is not proven, it was changed after its score"
        part = score.get("held_out")
        try:
            _check(all(len(part[name]) == 2 and 0 <= min(part[name]) and part[name][0] <= part[name][1] for name in BAR), "")
            return "it is not proven, its score is under the bar" if reaches(part) else ""
        except (KitError, TypeError, KeyError):
            return "it is not proven, its score is unreadable"


def load(path, is_project=True):
    """The kit in the file; KitError for one that cannot be used, whatever stands there."""
    try:
        with open(path, "rb", opener=_opener) as handle:
            _check(stat.S_ISREG(os.fstat(handle.fileno()).st_mode), "it is no plain file")
            text = handle.read(MOST_BYTES + 1)
        _check(len(text) <= MOST_BYTES, f"it is larger than {MOST_BYTES} bytes")
        raw = json.loads(text)
    except KitError:
        raise
    except OSError as error:
        raise KitError(f"it cannot be opened ({type(error).__name__})") from None
    except (ValueError, RecursionError):
        raise KitError("it is no JSON") from None
    return Kit(raw, os.path.basename(path) if re.fullmatch(r"[\w+#-]{1,40}\.json", os.path.basename(path), re.A)
               else "of an unsafe file name", is_project)


def _opener(path, flags):
    return os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK)  # no link followed, no wait at a pipe


@contextlib.contextmanager
def bounded(kit, lines=0, seconds=SECONDS):
    """Work with a project's kit on a path or on so many lines: past its time, or failing in any way, it ends as a KitError;
    so does a kit just under the bound at every file, which would hold up a large tree for hours. The clock is the processor's:
    a loaded host proves nothing against a kit. Python looks for the signal inside a running match too."""
    is_running = True

    def stop(*_):
        if not is_running:  # the timer ran out as the work ended
            return
        raise KitError(f"it took longer than {seconds:g} s over one file")

    if threading.current_thread() is not threading.main_thread():
        raise KitError("it cannot be timed outside the main thread")
    before, start = signal.signal(signal.SIGVTALRM, stop), time.process_time()
    try:
        signal.setitimer(signal.ITIMER_VIRTUAL, seconds)
        try:
            yield
        finally:
            is_running = False
            signal.setitimer(signal.ITIMER_VIRTUAL, 0)
        kit.late = max(0.0, kit.late + time.process_time() - start - A_PATH - A_LINE * lines)
        _check(kit.late < MOST_LATE, "it is too slow over many files")
    except KitError:
        raise
    except Exception as error:
        raise KitError(f"it failed on a file ({type(error).__name__})") from None
    finally:
        signal.signal(signal.SIGVTALRM, before)


def _check(is_so, reason):
    if not is_so:
        raise KitError(reason)


def _safe(names):
    plain = sorted(name for name in names if re.fullmatch(r"[a-z_]{1,20}", name))
    return f": {', '.join(plain[:3])}" if plain else ""


def _texts(value):
    return isinstance(value, list) and len(value) <= 200 and all(isinstance(one, str) and one for one in value)


def _patterns(raw, field):
    return [_pattern(one, f"`{field}`[{at}]") for at, one in enumerate(raw.get(field, []))]


def _pattern(text, where):
    _check(len(text) <= MOST_PATTERN * (4 if "with" in where else 1), f"{where} is too long")
    try:
        return re.compile(text, re.M)
    except (re.error, OverflowError, RecursionError):
        raise KitError(f"{where} is no pattern Python's `re` takes") from None
