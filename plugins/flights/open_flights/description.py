"""The `open-flights` tool's description: the build-and-land rule read from rules/life-cycle.md, never copied here, then
what a call does. A tool description is read from the prompt cache by every chat, so nothing in it changes between chats."""

from __future__ import annotations

import os
import re

RULE = os.path.join("rules", "life-cycle.md")
FRONTMATTER = re.compile(r"\A---\n.*?\n---\n+", re.S)
# Claude Code cuts a tool description of this many characters or more with `[truncated]`.
LIMIT = 4096
CALL = ("A call changes nothing. It lists each open worktree of the git repository holding `repo` (default: the working"
        " directory): path, branch, commits ahead of and behind the main checkout, uncommitted files (submodules'"
        " included), lock reason, age of the last commit.")


def compose(plugin_root: str) -> tuple[str, str | None]:
    """The description and, when the rule could not be read or is empty, why; then the description is CALL alone."""
    path = os.path.join(plugin_root, RULE)
    try:
        with open(path, encoding="utf-8") as f:
            rule = FRONTMATTER.sub("", f.read(), count=1).strip()
    except (OSError, UnicodeError) as error:
        return CALL, f"{path} cannot be read: {getattr(error, 'strerror', None) or error}"
    if not rule:
        return CALL, f"{path} is empty"
    return f"{rule}\n\n{CALL}", None


def length(text: str) -> int:
    """The characters Claude Code counts: UTF-16 code units."""
    return len(text.encode("utf-16-le")) // 2
