"""A kit put to a file: the definitions it holds and the outline a long one is told by."""
import collections
import functools
import re

from .source import Source

# Lines from 0. `first` and `last` hold the definition, `top` the comments and decorators above it, `line` its name.
Definition = collections.namedtuple("Definition", "name kind first last top line local")
FIRST_WORD = re.compile(r"[^\s(]*")
NEAR = 3  # lines a statement may start above the line its name stands on


@functools.lru_cache(maxsize=8)
def _any_of(names):
    return re.compile(rf"(?<!\w)(?:{'|'.join(map(re.escape, sorted(names))) or '(?!)'})(?!\w)")


def _is_in_reach(before):
    """May a name with this text before it on its line stand in a head? A quote or a comment mark leaves that open."""
    return before.count("(") <= before.count(")") or any(mark in before for mark in "\"'`#/*-;")


def unquoted(name):
    """A name in backticks is the text between them, whatever a pattern caught."""
    return name[1:-1] if len(name) > 2 and name[0] == name[-1] == "`" else name


def behind_body(source, first, at):
    """Does line `at` start with the `}` of the body the statement on `first` opened on its first lines, not of one inside it?
    A name may stand there, behind the body, however long that is."""
    opened = source.inside[at]
    if opened < 0 or not source.rest(at).startswith("}"):
        return False
    line = source.line_of(opened)
    return first <= line <= first + NEAR and source.inside[line] < source.starts[first]


class Reading:
    def __init__(self, kit, lines):
        self.kit, self.lines = kit, lines
        self._source = None
        self._opens = {}  # {line: what `_open` said of it}
        self._parents = {}

    @property
    def source(self):
        if self._source is None:
            self._source = Source(self.kit, self.lines)
        return self._source

    def _open(self, line):
        """(kind, name, line of the name, where the pattern ended) of the definition the statement on `line` opens, else None."""
        if line not in self._opens:
            self._opens[line] = self._opened(line)
        return self._opens[line]

    def _opened(self, line):
        source = self.source
        if source.indents[line] is None:
            return None
        if not self._may_open(source.rest(line)):
            return None
        around, head = source.inside[line], None
        for kind, pattern, inside in self.kit.definitions:
            if around < 0 and inside or around >= 0 and not inside and source.clean[around] != "{":
                continue
            head = source.head(line) if head is None else head
            found = pattern.match(head)
            if not found:
                continue
            name = found["name"]
            if not name or name in self.kit.control or inside and not inside.search(source.before(around)):
                continue
            origins = source.origins(line)
            at = source.line_of(origins[found.start("name")])
            if at - line > NEAR and not behind_body(source, line, at):
                continue
            return kind, unquoted(name), at, origins[found.end() - 1] + 1
        return None

    def definitions(self, names=None):
        out, seen = [], set()
        for line in self._candidates(names):
            opened = self._open(line)
            if opened is None or names is not None and opened[1].rstrip("?!=") not in names and opened[1] not in names:
                continue
            kind, name, at, end = opened
            if (at, name) in seen:  # a line further down in the same head
                continue
            seen.add((at, name))
            depth = self.source.indents[line]
            last = max(at, self.source.end(end, depth, kind == "value"))
            out.append(Definition(name, kind, line, last, self._top(line), at, self._is_local(line)))
        return out

    def _candidates(self, names):
        if names is None:
            return range(len(self.lines))
        back = NEAR if self.kit.joins != "nothing" else 0
        # Before the file is taken apart, and most files a search meets need not be: the lines whose text alone says that no
        # head starts there, and the names that stand inside an open bracket, which a head shows empty.
        near, closed, text = set(), set(), "\n".join(self.lines)
        at = start = 0
        for found in _any_of(frozenset(names)).finditer(text):
            line = text.count("\n", start, found.start())
            if line:
                at, start = at + line, text.rindex("\n", 0, found.start()) + 1
            before = text[start:found.start()]
            if _is_in_reach(before):
                near.update(range(max(0, at - back), at + 1))
            if before.lstrip().startswith("}"):
                closed.add(at)
        for at in closed:  # a name behind a body: the statement starts where that body was opened, or right above
            opened = self.source.inside[at]
            if opened >= 0:
                first = self.source.line_of(opened)
                near.update(range(max(0, first - NEAR), first + 1))
        return sorted(at for at in near if self._may_open(self.lines[at].strip()))

    def _may_open(self, text):
        if not text or text[0] in ")]}" or FIRST_WORD.match(text)[0] in self.kit.control:
            return False
        mark = self.kit.marks.match(text)
        return not mark or mark["a_string"] is not None or mark.end() < len(text)

    def _top(self, line):
        """The first of the comments, decorators and attributes that stand right above a line."""
        source, top = self.source, line
        depth = source.indents[line]
        while top > 0:
            above = top - 1
            around = source.inside[above]
            while around >= 0 and around != source.inside[line] and source.line_of(around) < above:  # inside a decorator's call
                above = source.line_of(around)
                around = source.inside[above]
            text = self.lines[above]
            is_comment = source.indents[above] is None and text.strip() and not source.rest(above).strip()
            is_mark = source.indents[above] == depth and any(one.match(source.rest(above)) for one in self.kit.above)
            if not (is_mark or is_comment and len(text) - len(text.lstrip()) >= depth):
                break
            top = above
        return top

    def _parent(self, line):
        """The line whose statement holds this one: the first above that stands further left."""
        if line not in self._parents:
            indents = self.source.indents
            depth, above = indents[line], line - 1
            while above >= 0:
                here = indents[above]
                if here is not None and here < depth:
                    if self.source.rest(above)[0] not in "{)]}>":
                        break
                    depth = here + 1  # `{` or `): int {` on its own line: the head stands above it, as far left
                    above -= 1
                else:
                    above = self._parents.get(above, above - 1)
            self._parents[line] = above
        return self._parents[line]

    def _is_local(self, line):
        above = self._parent(line)
        while above >= 0:
            opened = self._open(above)
            if opened and opened[0] == "function":
                return True
            above = self._parent(above)
        return False

    def outline(self):
        """[(line of the name, its text, is it inside a function)], in the order of the lines."""
        rows = {one.line: one.local for one in self.definitions() if one.kind != "value"}
        for line in range(len(self.lines)) if self.kit.outlined else ():
            if line not in rows and self.source.indents[line] is not None and any(one.match(self.source.head(line)) for one in self.kit.outlined):
                rows[line] = self._is_local(line)
        return [(line, self.lines[line].rstrip(), rows[line]) for line in sorted(rows)]
