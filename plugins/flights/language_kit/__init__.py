"""language_kit: everything flights knows about a language, one JSON data file per language (a kit), and the one door that
reads them. `of(root)` gives the languages of a checkout; what they answer:

- definitions(path, lines, names)  its definitions: name, kind (type, function, value), first and last line, top (the first
  line of the comments and decorators above), line (where the name stands), local (inside a function); `names` asks for some
- outline(path, lines)             the lines a long file is told by: its types and functions, and what a kit lists beside them
- is_code, is_test, is_generated   what a path is
- comments(path, lines)            the lines that are a comment and nothing else
- notes()                          the lines an answer carries: each kit left out and why, each language read without one

A kit is found in the checkout's flights folder (`project_home`), then in its main checkout's, then in `kits/`; a language without one is read with
`kits/general.json`. A project's kit is untrusted: checked, timed, and used only with the score `score` wrote into it.

- __main__.py: the commands a shell runs: definitions, paths, missing, sample, score.
- kit.py: one kit: its fields checked and compiled, the time a project's may take, the score that proves it.
- find.py: where kits stand, which one names an ending, where a new one goes, a path's place in git.
- source.py: a file's text with strings and comments blanked, its brackets paired, a statement's head and end.
- definitions.py: a kit put to a file: its definitions and its outline.
- census.py: the languages a repository has a real share of and no kit for, and the notice that names them.
- sample.py: the fixed choice of files a kit is written from and proven on.
- score.py: a kit held against the key an agent wrote by reading that sample.
- survey.py: what a proven kit reads in all the repository's files of its language, shown for faults the sample misses.
- kits/: the shipped kits, one per language, and general.json; `.h` is C++'s on purpose: its kit reads C headers, C's reads C++'s badly.
- languages.json: the names of the languages no kit is shipped for, and the endings that are no code. Settings files are
  no code (`.rc`, `.cfg` and their like): a repository whose `.rc` files really are code, Windows resource scripts, gets
  no kit line for them, which is accepted.
"""
import os
import re

from . import census, find
from .definitions import Reading
from .kit import KitError, bounded

LAID = r"^\s*\d*[+ -]?\| "  # the number and mark in front of a line laid out for a reader


class Languages:
    """The languages of one checkout. `given`, a kit under work, is put before every other, proven or not."""

    def __init__(self, root, given=None):
        self.root = os.path.realpath(root)
        self.kits, self.left_out = find.kits(self.root)
        if given is not None:
            self.kits.insert(0, given)
        self.unread = set()  # the languages of the files read with the general patterns
        self._missing = None

    def kit(self, path):
        """The kit that names the path's ending, or None."""
        ending = find.ending(path)
        for one in (ending, ending.lower()):  # `.R` or `.C` by its own case first, `Foo.PY` as `.py`
            found = next((kit for kit in self.kits if one in kit.endings), None)
            if found:
                return found
        return None

    def _with_kit(self, path, ask, lines=0):
        """What `ask(kit)` gives. A project's kit that fails or takes too long is left out from then on, and the next asked."""
        while True:
            kit = self.kit(path) or find.general()
            if not kit.is_project:
                return ask(kit)
            try:
                with bounded(kit, lines):
                    return ask(kit)
            except KitError as error:
                self.kits.remove(kit)
                self.left_out.append((kit.file, str(error)))

    def missing(self, timeout=60):
        """The languages with a real share of the repository and no kit, as census.missing gives them; asked of git once."""
        if self._missing is None:
            self._missing = census.missing(self, timeout)
        return self._missing

    def is_code(self, path):
        """An ending nobody knows is code where the repository has a real share of it."""
        kit = self.kit(path)
        if kit:
            return not kit.not_code
        ending = find.ending(path)
        return find.language(path) is not None or bool(find.unknown(ending)) and any(ending in row["endings"] for row in self.missing())

    def is_test(self, path):
        return self._with_kit(path, lambda kit: any(test.search(path) for test in kit.tests))

    def is_generated(self, path, head=""):
        """By its path, or by a mark in its first lines when `head` holds them."""
        def says(kit):
            return any(one.search(path) for one in kit.generated_paths) or any(one.search(head) for one in kit.generated_heads)

        return says(find.general()) or self._with_kit(path, says)

    def _reading(self, path, lines, ask):
        def read(kit):
            if kit is find.general() and find.ending(path):
                self.unread.add(find.language(path) or find.ending(path)[1:])
            return [] if kit.not_code else ask(Reading(kit, lines))

        return self._with_kit(path, read, len(lines))

    def definitions(self, path, lines, names=None):
        """In the order of their lines; with `names`, theirs alone, for a part of the work."""
        return self._reading(path, lines, lambda reading: reading.definitions(names))

    def outline(self, path, lines):
        """[(line, text, is it inside a function)] of the types, the functions and what the kit lists beside them."""
        return self._reading(path, lines, lambda reading: reading.outline())

    def comments(self, path, lines):
        """The numbers, from 0, of the lines that are a comment and nothing else."""
        def read(kit):
            if kit.not_code:
                return set()
            source = Reading(kit, lines).source
            return {at for at, line in enumerate(lines) if line.strip() and not source.rest(at).strip()}

        return self._with_kit(path, read, len(lines))

    def defined_in(self, path, laid):
        """The names a piece of the file, laid out with line numbers, defines outside its functions."""
        lines = [re.sub(LAID, "", line) for line in laid.split("\n")]
        return {one.name for one in self.definitions(path, lines) if not one.local}

    def notes(self):
        out = [f"KIT LEFT OUT {file}: {reason}." for file, reason in self.left_out]
        if self.unread:
            try:
                real = {row["language"]: row["kit"] for row in self.missing()}
            except ValueError as error:
                out.append(f"KITS NOT COUNTED: {error}.")
                real = None
            # A stray ending no list calls code (.expected, .inc) is worth no line.
            for language in sorted(self.unread & {*(real or ()), *find.listed()[0].values()}):
                # A kit that stands there and was left out is not paid for again unasked.
                spawn = language in (real or ()) and not census.left_out(self, real[language])
                tail = ("; tell the main chat to spawn flights:kit-writer." if spawn
                        else "." if real is None or language in real else ", in too few files for a kit of its own.")
                if not find.CHECKED_NAME.fullmatch(language):
                    language = "of an unnamed ending"
                out.append(f"NO KIT {language}: read with general patterns, definitions may be missing here{tail}")
        return out


_READ = {}  # {root: Languages} of this process: one call, one read of each kit


def of(root):
    root = os.path.realpath(root)
    if root not in _READ:
        _READ[root] = Languages(root)
    return _READ[root]


def spoken():
    """The notes of every checkout this process read."""
    return list(dict.fromkeys(note for languages in _READ.values() for note in languages.notes()))


def carry(out):
    """The notes of a tool that works in several processes: this one's are added to OUT/kits.txt, and all come back."""
    place = os.path.join(out, "kits.txt")
    try:
        with open(place, encoding="utf-8") as handle:
            before = handle.read().splitlines()
    except FileNotFoundError:
        before = []
    notes = list(dict.fromkeys([*before, *spoken()]))
    if notes != before:
        with open(place, "w", encoding="utf-8") as handle:
            handle.write("\n".join(notes) + "\n")
    return notes


def stem(path):
    """The name a source file and its tests share."""
    name = os.path.basename(path)
    marked = re.match(r"(.+?)\.(?:test|spec|e2e)\.", name)
    bare = marked[1] if marked else name.split(".")[0]
    return re.sub(r"^test_|[._-](?:test|spec|e2e)$|(?<=[a-z0-9])(?:Tests?|Spec)$", "", bare)
