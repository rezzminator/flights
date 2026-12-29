"""The `open-flights` tool's description: the persona read from agent-rules/persona.md, the build-and-land rule read
from rules/life-cycle.md, neither copied here, then what a call does. A tool description is read from the prompt cache by every chat, so nothing in it changes between chats."""

from __future__ import annotations

import os
import re

PERSONA = os.path.join("agent-rules", "persona.md")
RULE = os.path.join("rules", "life-cycle.md")
FRONTMATTER = re.compile(r"\A---\n.*?\n---\n+", re.S)
# Claude Code cuts a tool description of this many characters or more with `[truncated]`.
LIMIT = 4096
CALL = ("A call changes nothing: it lists `repo`'s open worktrees, each with path, branch, commits ahead/behind the"
        " main checkout, uncommitted files, lock reason, last commit's age.")


def read(plugin_root: str, rel: str) -> tuple[str, str | None]:
    """The text of a shipped law file less its frontmatter; "" and why when it could not be read or is empty."""
    path = os.path.join(plugin_root, rel)
    try:
        with open(path, encoding="utf-8") as f:
            text = FRONTMATTER.sub("", f.read(), count=1).strip()
    except (OSError, UnicodeError) as error:
        return "", f"{path} cannot be read: {getattr(error, 'strerror', None) or error}"
    return (text, None) if text else ("", f"{path} is empty")


def compose(plugin_root: str) -> tuple[str, str | None, str | None]:
    """The description, why the rule is left out of it, and why the persona is; each None where it is in."""
    persona, persona_fault = read(plugin_root, PERSONA)
    rule, fault = read(plugin_root, RULE)
    return "\n\n".join(part for part in (persona, rule, CALL) if part), fault, persona_fault


def length(text: str) -> int:
    """The characters Claude Code counts: UTF-16 code units."""
    return len(text.encode("utf-16-le")) // 2
