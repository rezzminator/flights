"""The rules for Codex: the persona as it stands, and each shipped `{plugin root}/rules/{stem}.md` as session context, its frontmatter dropped and each
`flights:{agent}` written as the Codex role `flights-{agent}`, unless the Codex home's AGENTS.md already carries it."""

from __future__ import annotations

import os
import re

from open_flights.description import FRONTMATTER, PERSONA, read

# engine-sync's global rules, in {codex home}/AGENTS.md and in OpenCode's instructions file, label each rule `<!-- rule: flights/rules/{stem}.md -->`;
# a fence compiled while the rules were linked labels it `<!-- rule: {rules dir}/flights-{stem}.md -->`.
COMPILED = "<!-- rule: (?:flights/rules/{stem}|[^\n]*/flights-{stem})\\.md -->"


class Unreadable(Exception):
    """A rule or AGENTS.md could not be read; the message names it."""


def stems(folder: str) -> list[str]:
    """The stems of the *.md files in folder, sorted; a folder that cannot be listed raises."""
    try:
        return sorted(n[:-3] for n in os.listdir(folder) if n.endswith(".md"))
    except OSError as error:
        raise Unreadable(f"{folder} cannot be read: {error.strerror}") from None


def dashed(text: str, agents: list[str]) -> str:
    """Each `flights:{agent}` written `flights-{agent}`, word-bounded as engine-sync does: `p:a` never touches `p:a-b`."""
    for agent in agents:
        text = re.sub(rf"flights:{re.escape(agent)}(?![\w-])", f"flights-{agent}", text)
    return text


def carried(home: str | None) -> tuple[str, str | None]:
    """The Codex home's AGENTS.md text ("" when absent) and, when it could not be read, the reason; an unknown home
    (None) is unread, never a relative AGENTS.md of whatever folder the hook runs in."""
    if home is None:
        return "", "the Codex home is unknown, so its AGENTS.md was not read"
    path = os.path.join(home, "AGENTS.md")
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read(), None
    except FileNotFoundError:
        return "", None
    except OSError as error:
        return "", f"{path} cannot be read: {error.strerror}"


def text(folder: str, stem: str, agents: list[str]) -> str:
    """The rule as Codex and OpenCode get it: under its own label, without frontmatter, the agents in their spelling."""
    path = os.path.join(folder, stem + ".md")
    try:
        with open(path, encoding="utf-8") as f:
            body = FRONTMATTER.sub("", f.read(), count=1)
    except OSError as error:
        raise Unreadable(f"{path} cannot be read: {error.strerror}") from None
    return f"<!-- rule: flights/{stem}.md -->\n{dashed(body, agents).strip()}"


def persona(plugin_root: str) -> str:
    """The persona, given whatever AGENTS.md holds: engine-sync does not carry it."""
    text, why = read(plugin_root, PERSONA)
    if why:
        raise Unreadable(why)
    return text


def context(plugin_root: str, home: str | None) -> tuple[str | None, str | None]:
    """The rules AGENTS.md lacks, joined, or None when it carries them all; and the reason AGENTS.md went unread, when
    it did (every rule is then given: a rule twice beats a rule missing)."""
    agents = stems(os.path.join(plugin_root, "agents"))
    folder = os.path.join(plugin_root, "rules")
    compiled, unread = carried(home)
    parts = []
    for stem in stems(folder):
        if re.search(COMPILED.format(stem=re.escape(stem)), compiled):
            continue
        parts.append(text(folder, stem, agents))
    return ("\n\n".join(parts) or None), unread
