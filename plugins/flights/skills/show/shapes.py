"""What a definition looks like to the show kit, in Go, Python, JavaScript and TypeScript, Rust, the C family and
shell functions: the line that opens one, where it ends, and the
indented `name=value` that only passes an argument."""
import re

from textfile import indent

WORD = r"(?:func|function|def|class|type|interface|struct|enum|const|let|var|val|fn|trait|impl|module|namespace|macro_rules!|describe|it|test)"
OUTLINE = re.compile(rf"^(?:\s{{0,4}}|\t)(?:(?:export|default|pub(?:\([^)]*\))?|public|private|protected|static|async|abstract|declare)\s+)*{WORD}\b\s*[\w(*'\"`]")
QUOTED = r"""(?s:\"\"\".*?\"\"\"|'''.*?''')|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`"""
MODIFIERS = r"(?:(?:export|default|pub(?:\([^)]*\))?|public|private|protected|internal|static|async|abstract|final|override|declare|readonly|unsafe|extern)\s+)*"


def definition(name):
    """The pattern of a line that opens the definition of the (escaped) name, in the languages this module covers."""
    forms = (
        rf"{WORD}\b(?:\s*\([^)]*\))?[\s*]*\b{name}\b",
        rf"{name}\s*(?:=|:)\s*(?:async\s*)?(?:function|\(|\w+\s*=>)",
        rf"(?:[\w<>\[\],:&*]+\s+)?{name}\s*\([^;]*\)\s*(?::[^{{;]*|->[^{{;]*)?\{{\s*$",
        rf"{name}\s*(?::[^=]+)?=\s*\S",
        rf"\s*{name}\(\)\s*\{{",
    )
    return re.compile(rf"^\s*{MODIFIERS}(?:{'|'.join(forms)})")


def argument(path, lines, index):
    """Is line `index` an indented `name=value` inside a call's or a signature's parentheses, so no definition?"""
    if not re.match(r"\s+[\w$]+\s*=(?!=)", lines[index]):
        return False
    # shortcut: strings and comments are blanked by pattern, not by the language's grammar; parse it if that misleads.
    comment = r"#" if path.endswith((".py", ".rb", ".sh", ".bash", ".ex", ".exs")) else r"//|/\*(?s:.*?)\*/"
    before = re.sub(rf"{QUOTED}|(?:{comment})[^\n]*", lambda found: "\n" * found[0].count("\n"), "\n".join(lines[:index]))
    closed = 0
    for text in reversed(before.split("\n")):
        for char in reversed(text):
            if char in ")]}":
                closed += 1
            elif char in "([{":
                if not closed:
                    return char == "(" and not re.match(r"\s*(var|const|type)\s*\($", text)
                closed -= 1
        if not closed and text[:1].strip():
            break
    return False


def block(lines, start):
    """First and last line of the definition on line `start`. Unlike the review kit's, it is never cut short, and a
    definition that opens nothing is one line, under the comment lines that stand right above it."""
    depth = indent(lines[start])
    first = start
    while (first > 0 and lines[first - 1].strip() and indent(lines[first - 1]) == depth
           and re.match(r"\s*(//|#|\*|/\*|@|--)", lines[first - 1])):
        first -= 1

    text = "\n".join(lines)
    quoted = set()  # lines that go on inside a triple-quoted string: their indent says nothing
    for found in re.finditer(r'(?s)""".*?"""|\'\'\'.*?\'\'\'', text):
        opening = text.count("\n", 0, found.start())
        quoted.update(range(opening + 1, opening + 1 + found[0].count("\n")))

    def past_body(at):
        while at < len(lines) and (at in quoted or not lines[at].strip() or indent(lines[at]) > depth):
            at += 1
        return at

    end = start + 1
    opened = lines[start].rstrip().endswith(("{", "(", "[", ":", ",", "=", "=>", "`"))
    if not opened and not (end < len(lines) and lines[end].strip() and indent(lines[end]) > depth):
        return first, start
    end = past_body(end)
    if end < len(lines) and re.match(r"\s*[)\]}`]", lines[end]):
        def code(at):
            return re.sub(r"\s+(#|//).*", "", lines[at]).rstrip() if at < len(lines) else ""

        while code(end).endswith(("{", "(")) and end + 1 < len(lines):
            end = past_body(end + 1)
        if not code(end).endswith((":", "=>")):
            return first, min(end, len(lines) - 1)
        end = past_body(end + 1)  # a body no bracket closes: it ends with its last deeper line
    end -= 1
    while end > start and not lines[end].strip():
        end -= 1
    return first, end
