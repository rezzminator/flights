#!/usr/bin/env python3
"""The coding, observability and testing rules inside the definitions of the agents that write code: each of plugins/flights/agent-rules/,
verbatim, between two marker lines at the end of the definition.
  scripts/agent-rules.py         writes them
  scripts/agent-rules.py check   writes nothing; prints one FAIL line per definition that differs, exits 1
Exits 2 when a rule or a definition cannot be read, or a definition's markers are not one pair."""

import sys
from pathlib import Path

RULES = ["persona", "observability", "testing"]
AGENTS = ["foreman", "foreman-sonnet", "lander", "speccer"]
BEGIN = "<!-- agent-rules: rendered by scripts/agent-rules.py from agent-rules/; edit there -->\n"
END = "<!-- /agent-rules -->\n"


class Broken(Exception):
    pass


def block(plugin):
    texts = []
    for rule in RULES:
        text = (plugin / "agent-rules" / f"{rule}.md").read_text(encoding="utf-8").strip()
        if not text:
            raise Broken(f"agent-rules/{rule}.md is empty")
        texts.append(text)
    return BEGIN + "\n" + "\n\n".join(texts) + "\n\n" + END


def rendered(text, want, name):
    """The definition text holding want: in place of its one marker pair, else added at its end."""
    begins, ends = text.count(BEGIN), text.count(END)
    if (begins, ends) == (0, 0):
        return text.rstrip("\n") + "\n\n" + want
    if (begins, ends) != (1, 1) or text.index(END) < text.index(BEGIN):
        raise Broken(f"agents/{name}.md holds {begins} begin and {ends} end markers, not one pair in that order")
    return text[:text.index(BEGIN)] + want + text[text.index(END) + len(END):]


def main(argv, plugin):
    if argv not in ([], ["check"]):
        print("usage: agent-rules.py [check]", file=sys.stderr)
        return 2
    try:
        want = block(plugin)
        found = []
        for name in AGENTS:
            path = plugin / "agents" / f"{name}.md"
            text = path.read_text(encoding="utf-8")
            found.append((path, text, rendered(text, want, name)))
    except (OSError, UnicodeError, Broken) as error:
        print(f"ERROR agent rules: {error}")
        return 2
    stale = [(path, new) for path, text, new in found if text != new]
    if argv:
        for path, _ in stale:
            print(f"FAIL agent rules: agents/{path.name} differs from agent-rules/; fix: scripts/agent-rules.py")
        if not stale:
            print(f"PASS agent rules: {len(found)} definitions current")
        return 1 if stale else 0
    for path, new in stale:
        path.write_text(new, encoding="utf-8")
    print(f"wrote {len(stale)} of {len(found)} definitions")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], Path(__file__).resolve().parents[1] / "plugins" / "flights"))
