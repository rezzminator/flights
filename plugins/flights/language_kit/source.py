"""One file's text made readable by patterns: strings and comments blanked, brackets paired; the head a statement starts
with, on one line; the line it ends on."""
import bisect
import functools
import re

HEAD, HEAD_LINES = 400, 12  # characters and lines a head is followed for
STOP = re.compile(r"[()\[\]{};\n]")
PAIR = {")": "(", "]": "[", "}": "{"}


class Source:
    """`clean` is the text, character for character: a comment is spaces, a string is `"` + NULs + `"`, also over lines."""

    def __init__(self, kit, lines):
        self.kit, self.lines, self._before = kit, lines, {}
        text = "\n".join(lines).replace("\0", " ")
        self.starts = [0]
        for line in lines:
            self.starts.append(self.starts[-1] + len(line) + 1)
        self.opened = {}  # {a line a comment runs on to: the line that comment starts on}
        self.clean = kit.marks.sub(self._blank, text)
        self.pairs, self.inside = self._brackets()

    def _blank(self, found):
        said = found[0]
        if found["a_string"] is not None:
            return '"' + "\0" * (len(said) - 2) + '"' if len(said) > 1 else said
        if "\n" in said.strip():
            line = bisect.bisect_right(self.starts, found.start() + len(said) - len(said.lstrip())) - 1
            for after in range(line + 1, line + 1 + said.strip().count("\n")):
                self.opened[after] = self.opened.get(line, line)
        return "\n".join(" " * len(line) for line in said.split("\n"))

    def _brackets(self):
        """{opening bracket: its closing one}, and for each line the innermost bracket open at its start, else -1. A closing
        bracket that fits nothing is passed over."""
        clean, starts, count = self.clean, self.starts, len(self.lines)
        pairs, inside, stack, line = {}, [-1] * count, [], 0
        for found in re.finditer(r"[()\[\]{}]", clean):
            at = found.start()
            while line < count and starts[line] <= at:
                if stack and clean[stack[-1]] != "{":
                    self._drop_unclosed(stack, line)
                inside[line] = stack[-1] if stack else -1
                line += 1
            char = found[0]
            if char in "([{":
                stack.append(at)
                continue
            for back in range(len(stack) - 1, -1, -1):
                if clean[stack[back]] == PAIR[char]:
                    pairs[stack[back]] = at
                    del stack[back:]
                    break
                if clean[stack[back]] == "{":
                    break
        for left in range(line, count):
            self._drop_unclosed(stack, left)
            inside[left] = stack[-1] if stack else -1
        return pairs, inside

    def _drop_unclosed(self, stack, line):
        """An open `(` ends where a line starts with a word as far left as the line that opened it: a quote was misread."""
        while stack and self.clean[stack[-1]] != "{" and self.indents[line] is not None and re.match(r"\w", self.rest(line)):
            if self.indents[line] > (self.indents[self.line_of(stack[-1])] or 0):
                return
            stack.pop()

    def line_of(self, at):
        return min(bisect.bisect_right(self.starts, at), len(self.lines)) - 1

    @functools.cached_property
    def indents(self):
        """The indent of each line; None where it says nothing: a blank line, a comment, the inside of a string."""
        out, clean = [], self.clean
        for line in range(len(self.lines)):
            start = self.starts[line]
            text = clean[start:self.starts[line + 1] - 1]
            bare = text.lstrip()
            out.append(len(text) - len(bare) if bare and (start == 0 or clean[start - 1] != "\0") else None)
        return out

    def rest(self, line):
        """The line's text from its indent on."""
        return self.clean[self.starts[line] + (self.indents[line] or 0):self.starts[line + 1] - 1]

    def close(self, at, depth):
        """The bracket that closes the one at `at`. A `}` that is not where the indent expects it is looked for by indent: one
        quote misread must not carry a body to the end of the file. A `}` further left than the statement is its parent's:
        it closes nothing here, and only a pair that ends before it counts."""
        found = self.pairs.get(at)
        if self.clean[at] != "{":
            return found
        opened = self.line_of(at)
        if found is not None and (self.line_of(found) == opened or self.indents[self.line_of(found)] == depth):
            return found
        for line in range(opened + 1, len(self.lines)):
            if self.indents[line] is not None and self.indents[line] <= depth:
                stop = self.starts[line] + self.indents[line]
                if self.rest(line)[0] != "}":
                    return found
                if self.indents[line] == depth:
                    return stop
                return found if found is not None and found <= stop else None
        return found

    def _goes_on(self, line, depth, joins, is_closed):
        """The line the statement goes on with after `line`, else None."""
        after = line + 1
        while after < len(self.lines) and self.indents[after] is None:
            after += 1
        if after == len(self.lines):
            return None
        text = self.rest(after)
        # a closing bracket further left than the statement is its parent's
        closes_parent = text[0] in ")]}" and self.indents[after] < depth
        if self.kit.continues.match(text) and not (is_closed and text[0] == "{") and not closes_parent:
            return after
        if is_closed:
            return None
        is_on = self.indents[after] > depth and joins != "nothing" or joins == "any" or self.lines[line].endswith("\\")
        return after if is_on else None

    def _closed(self, at):
        return self.clean[max(0, at - 200):at].rstrip()[-1:] == "}"

    def _slices(self, line):
        """The parts of `clean` that make the head of the statement on `line`: brackets with nothing between them."""
        depth, joins = self.indents[line], self.kit.joins
        at = self.starts[line] + depth
        size, first = 0, line
        while size < HEAD:
            stop = STOP.search(self.clean, at)
            if not stop:
                yield at, len(self.clean)
                return
            end = stop.start()
            char = stop[0]
            size += end - at + 1
            if char in "([{":
                yield at, end + 1
                close = self.close(end, depth)
                if close is None or close <= end:
                    return
                yield close, close + 1
                at = close + 1
            elif char == "\n":
                yield at, end
                here = self.line_of(end)
                on = None if joins == "nothing" or here - first > HEAD_LINES else self._goes_on(here, depth, joins, self._closed(end))
                if on is None:
                    return
                yield end, end + 1
                at = self.starts[on]
            else:
                yield at, end + (char == ";")
                return

    def head(self, line):
        said = "".join([self.clean[a:b] for a, b in self._slices(line)]).replace("\0", "")
        return re.sub(r"\s+", " ", said)[:2 * HEAD]

    def origins(self, line):
        """Where each character of `head(line)` stands in the text."""
        out, spaced = [], False
        for first, last in self._slices(line):
            for at in range(first, last):
                char = self.clean[at]
                if char == "\0" or char.isspace() and spaced:
                    continue
                spaced = char.isspace()
                out.append(at)
        return out

    def before(self, at):
        """The statement up to and with the bracket at `at`, the lines before it that no `;` or `}` ends included."""
        if at not in self._before:
            text = self.clean[max(0, at - 2 * HEAD):at]
            cut = max(text.rfind(char) for char in ";{}")
            self._before[at] = re.sub(r"\s+", " ", text[cut + 1:].replace("\0", "")).strip() + " " + self.clean[at]
        return self._before[at]

    def end(self, at, depth, is_value):
        """The last line of a statement read up to `at`, its body included. A pattern may end on the bracket that opens it."""
        body = self.kit.body
        braced = self.clean[at - 1] == "}"
        if self.clean[at - 1] in "([{":
            at -= 1
        while True:
            stop = STOP.search(self.clean, at)
            if not stop:
                return len(self.lines) - 1
            end, char = stop.start(), stop[0]
            line = self.line_of(end)
            if char in "([{":
                braced |= char == "{"
                close = self.close(end, depth)
                if close is None or close <= end:
                    return self._deeper(line, depth, is_value)
                at = close + 1
            elif char == "\n":
                if body in ("indent", "end"):
                    return self._deeper(line, depth, is_value)
                on = self._goes_on(line, depth, "deeper" if body == "bracket" or braced else "nothing", self._closed(end))
                if on is None:
                    return line if body == "bracket" or braced else self._deeper(line, depth, is_value)
                at = self.starts[on]
            elif char == ";" and body in ("indent", "end"):
                at = end + 1
            else:
                return line if char == ";" or self.clean[at:end].strip() or line == 0 else self.line_of(self._last_said(end))

    def _last_said(self, at):
        """The last character before `at` that is no space."""
        start = max(0, at - 5_000)
        return start + max(0, len(self.clean[start:at].rstrip()) - 1)

    def _deeper(self, line, depth, is_value):
        """The last of the deeper lines after `line`, and the end word under them in a language that has one. A comment is one of
        them when the line it starts on stands as far in as the first of them, all its lines with it."""
        last, at, body = line, line + 1, None
        while at < len(self.lines) and (self.indents[at] is None or self.indents[at] > depth):
            text, indent = self.lines[at], self.indents[at]
            body = indent if body is None else body
            first = self.opened.get(at, at)
            if indent is None and self.indents[first] is None:
                text = self.lines[first]
            if indent is not None or self.clean[self.starts[at] - 1] == "\0" or body and text.strip() and len(text) - len(text.lstrip()) >= body:
                last = at
            at += 1
        if (self.kit.body in ("end", "any") and at < len(self.lines) and self.indents[at] == depth
                and self.kit.ends.match(self.rest(at)) and not (is_value and last == line)):
            return at
        return last
