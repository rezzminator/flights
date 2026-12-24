"""A kit held against a key: what an agent wrote down by reading the sampled files, checked against them before it counts."""
import json
import os
import re
import tempfile

from . import find
from .definitions import behind_body, unquoted
from .kit import BAR, KINDS, KitError, content, load, reaches, share
from .sample import HEAD, choose
from .source import Source
from .survey import cut, told as all_files

ROW = re.compile(rf"({'|'.join(KINDS)}) (\S.*) (\d+)(?:-(\d+))?")
NAME_WITHIN = 4  # the first lines of a definition, one of which must hold its name
FEWEST, FEWEST_HELD = 5, 10  # types and functions a score needs at all, and in the held-out part to stand alone
GENERATED = 4  # one file in so many of a part may be marked generated in the key
WORST = 25  # misses printed of each sort
MOST_WRONG = 40


class KeyWrong(ValueError):
    """The key does not fit the sampled files; the message lists where."""


def read_key(path, root):
    """(the sample the key belongs to, {path: lines}, {path: (is a test, [(kind, name, first, last, line of the name)]), or
    None for one marked generated}), lines from 0."""
    try:
        with open(path, encoding="utf-8") as handle:
            key = json.load(handle)
        commit, endings, files = key["commit"], key["endings"], key["files"]
        if not (isinstance(commit, str) and isinstance(files, dict) and endings and all(isinstance(one, str) for one in endings)):
            raise TypeError
    except (OSError, UnicodeDecodeError) as error:
        raise ValueError(f"the key cannot be read ({type(error).__name__})") from None
    except (ValueError, KeyError, TypeError) as error:
        where = f", line {error.lineno}: {error.msg}" if isinstance(error, json.JSONDecodeError) else ""
        raise KeyWrong(f"it is no JSON object of `commit`, `endings` and `files`, as `sample` prints it{where}") from None
    chosen, texts = choose(root, endings, commit)
    wrong = [f"{path}: not in the key, every sampled file is" for path in texts if path not in files]
    wrong += [f"{path}: not in the sample of this commit" for path in files if path not in texts]
    read = {}
    for path, said in files.items():
        if path in texts:
            read[path] = _file(path, said, texts[path], wrong)
    for part in ("write", "held_out"):
        marked = sum(read.get(path, True) is None for path in chosen[part])
        if marked * GENERATED > len(chosen[part]):
            wrong.append(f"{part}: {marked} of its {len(chosen[part])} files are marked generated, at most a quarter of a part's files may be")
    if wrong:
        raise KeyWrong("\n".join(wrong[:MOST_WRONG] + ([f"… {len(wrong) - MOST_WRONG} more"] if len(wrong) > MOST_WRONG else [])))
    return chosen, texts, read


def _file(path, said, lines, wrong):
    if isinstance(said, dict) and set(said) == {"generated"} and said["generated"] is True:
        return None
    if not (isinstance(said, dict) and set(said) == {"test", "definitions"} and isinstance(said["definitions"], list)):
        wrong.append(f"{path}: is no object of `test` and `definitions`")
        return False  # not the None of a generated mark
    if not isinstance(said["test"], bool):
        wrong.append(f"{path}: `test` is neither true nor false")
    rows, seen, source = [], set(), None
    for row in said["definitions"]:
        found = ROW.fullmatch(row) if isinstance(row, str) else None
        if not found:
            wrong.append(f"{path}: {json.dumps(row)[:80]} is not `{'|'.join(KINDS)} NAME FIRST-LAST`")
            continue
        kind, name, first, last = found[1], unquoted(found[2]), int(found[3]), int(found[4] or found[3])
        if not 1 <= first <= last <= len(lines):
            wrong.append(f"{path}: {row}: the file has lines 1-{len(lines)}")
            continue
        at = next((line for line in range(first - 1, min(last, first - 1 + NAME_WITHIN)) if name in lines[line]), None)
        if at is None:
            source = source or Source(find.general(), lines)
            at = next((line for line in range(first - 1, last) if name in lines[line] and behind_body(source, first - 1, line)), None)
        if at is None:
            wrong.append(f"{path}: {row}: no line {first}-{min(last, first - 1 + NAME_WITHIN)} holds the name "
                         f"(FIRST is its own first line, not a comment's or an attribute's above it); line {first} is: {cut(lines[first - 1])}")
        elif (name, first) in seen:
            wrong.append(f"{path}: {row}: stands there twice")
        else:
            seen.add((name, first))
            rows.append((kind, name, first - 1, last - 1, at))
    return said["test"], sorted(rows, key=lambda row: row[2])


def _bare(name):
    """The name as the tools look it up: `Fluent::Plugin` is found as `Plugin`, `empty?` as `empty`."""
    return re.split(r"::|\.", name.rstrip("?!="))[-1] or name


class Part:
    """The kit's answers for some files beside the key's."""

    def __init__(self, languages, paths, texts, key):
        self.counts = {name: [0, 0] for name in (*BAR, "outline", "values")}
        self.missed, self.ends, self.false, self.tests = [], [], [], []
        for path in paths:
            self._file(languages, path, texts[path], *key[path])

    def _add(self, name, is_so):
        self.counts[name][0] += bool(is_so)
        self.counts[name][1] += 1

    def _file(self, languages, path, lines, is_test, rows):
        said = languages.is_test(path)
        self._add("tests", said == is_test)
        if said != is_test:
            self.tests.append(f"{path}: the key says {'a test' if is_test else 'no test'}")
        got = languages.definitions(path, lines)
        outlined = {line for line, _, _ in languages.outline(path, lines)}
        used = set()
        for kind, name, first, last, at in rows:
            start = at if at - first >= NAME_WITHIN else first  # a name behind its body is looked for where it stands
            here = [one for one in got if _bare(one.name) == _bare(name) and start - NAME_WITHIN < one.line < start + NAME_WITHIN and id(one) not in used]
            mate = min(here, key=lambda one: (one.kind != kind, abs(one.line - first)), default=None)
            if mate:
                used.add(id(mate))
            is_found = mate is not None and mate.kind == kind
            if kind == "value":
                self._add("values", is_found)
                continue
            self._add("found", is_found)
            self._add("outline", any(line in outlined for line in range(start, start + NAME_WITHIN) if line < len(lines) and name in lines[line]))
            if not is_found:
                self.missed.append(f"{path}:{first + 1}: {kind} {name}{f', read as a {mate.kind}' if mate else ''}: {cut(lines[first])}")
                continue
            is_whole = mate.top <= first <= mate.line and mate.last == last
            self._add("whole", is_whole)
            if not is_whole:
                self.ends.append(f"{path}:{first + 1}: {kind} {name} is {first + 1}-{last + 1}, read as {mate.first + 1}-{mate.last + 1}: {cut(lines[last])}")
        for one in got:
            if one.kind != "value":
                self._add("false", id(one) not in used)
                if id(one) not in used:
                    self.false.append(f"{path}:{one.line + 1}: {one.kind} {one.name}: {cut(lines[one.line])}")

    def line(self, title, names):
        counts = ((name, *self.counts[name]) for name in names)
        return f"{title}: " + " · ".join(f"{name} {a}/{b} {share(a, b) if name != 'false' or b else 0:.1%}" for name, a, b in counts)

    def told(self, title):
        said = [self.line(title, self.counts)]
        for word, rows in (("MISSED", self.missed), ("ENDS WRONG", self.ends), ("FALSE", self.false), ("TEST WRONG", self.tests)):
            said += [f"  {word} {row}" for row in rows[:WORST]] + ([f"  {word} … {len(rows) - WORST} more"] if len(rows) > WORST else [])
        return said


def score(kit_file, key_file, root, languages_of):
    """(the lines to print, is the kit proven). Writes the score into a kit that reaches the bar, and takes an old one out of a
    kit that does not. `languages_of(root, kit)` reads with the kit under work before every other."""
    kit = load(kit_file)
    if kit.not_code:
        return [f"{kit.language} is said to be no code: such a kit counts without a score."], True
    chosen, texts, key = read_key(key_file, root)
    languages, lacks = languages_of(root, kit), []
    if not set(chosen["endings"]) <= set(kit.endings):
        raise ValueError("the key samples an ending the kit does not name")
    more = set(kit.endings) - set(chosen["endings"])
    if any(find.ending(path) in more for path in find.tracked(root)):
        lacks.append(f"files with {', '.join(sorted(more))} are tracked and not sampled: run `sample` with every ending of the kit")
    sampled = {name: [path for path in chosen[name] if key[path] is not None] for name in ("held_out", "write")}
    parts = {name: Part(languages, sampled[name], texts, key) for name in sampled}
    marks = {path: languages.is_generated(path, "\n".join(texts[path])[:HEAD]) for path in texts}
    generated = [path for path in texts if marks[path] and key[path] is not None]
    unmarked = [path for path in texts if not marks[path] and key[path] is None]
    if kit not in languages.kits:
        raise KitError(f"the kit cannot be used: {next(why for file, why in reversed(languages.left_out) if file == kit.file)}")
    held = parts["held_out"].counts["found"][1]
    judged, by, paths = parts["held_out"], "the held-out files", sampled["held_out"]
    out = parts["held_out"].told("HELD OUT") if chosen["held_out"] else []
    out += parts["write"].told("WRITTEN FROM")
    if held < FEWEST_HELD:
        paths = sampled["held_out"] + sampled["write"]
        judged = Part(languages, paths, texts, key)
        by = f"all sampled files, for the held-out ones hold {held} types and functions and {FEWEST_HELD} are needed"
    plain = languages_of(root, None)
    plain.kits = []  # every ending read with the general patterns
    title = "GENERAL PATTERNS ALONE, " + ("held out" if judged is parts["held_out"] else "all sampled files")
    out.append(Part(plain, paths, texts, key).line(title, BAR))
    in_all = judged.counts["found"][1]
    if in_all < FEWEST:
        lacks.append(f"the key holds {in_all} types and functions, at least {FEWEST} are needed")
    if generated:
        lacks.append(f"the kit calls sampled files generated: {', '.join(generated[:5])}")
    if unmarked:
        lacks.append(f"the key marks files generated that the kit's `generated` patterns do not match: {', '.join(unmarked[:5])}")
    lacks = reaches(judged.counts) + lacks
    out.append(f"JUDGED BY {by}.")
    place = _own_place(kit_file, root)
    raw = {name: value for name, value in kit.raw.items() if name != "score"}
    if not lacks:
        raw["score"] = {"content": content(raw), "commit": chosen["commit"], "held_out": {name: judged.counts[name] for name in BAR},
                        "judged_by": "held-out files" if judged is parts["held_out"] else "all sampled files"}
    if place and raw != kit.raw:
        if load(kit_file).raw != kit.raw:
            raise ValueError("the kit was changed while it was scored: score it again")
        _write(place, raw)
    if lacks:
        return [*out, *(f"NOT PROVEN: {lack}." for lack in lacks)], False
    if not place:
        return [*out, f"NOT PROVEN: it reaches the bar, but no score is written into a file outside {find.new_folder(root)}."], False
    return [*out, f"PROVEN: the score stands in {place}; any later edit of the kit undoes it.", *all_files(languages, root, kit)], True


def _own_place(file, root):
    """The kit's path when it stands in a kit folder of this repository that is no link to elsewhere, else None."""
    folder = os.path.realpath(os.path.dirname(os.path.abspath(file)))
    return os.path.join(folder, os.path.basename(file)) if folder in find.folders(os.path.realpath(root)) else None


def _write(place, raw):
    """The whole file or none of it."""
    handle, beside = tempfile.mkstemp(dir=os.path.dirname(place), prefix=".score-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as opened:
            json.dump(raw, opened, indent=1, ensure_ascii=False)
            opened.write("\n")
        os.chmod(beside, 0o644)
        os.replace(beside, place)
    except BaseException:
        os.unlink(beside)
        raise
