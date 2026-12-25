"""The leftover rule links: every symlink named `flights-{stem}.md` directly in the rules folder that points at a
`rules/{stem}.md`, which is what earlier versions made. Any other link of such a name is the user's own."""

from __future__ import annotations

import os

PREFIX = "flights-"
# The line a chat hears when a link could not be removed is this prefix and the reason.
NOT_REMOVED = "Flights rule links not removed: "


class NotRemoved(Exception):
    """The links could not be looked for or removed; the message is the reason the line names."""


def rules_dir(env: dict[str, str]) -> str:
    """$CLAUDE_CONFIG_DIR/rules, else the rules folder of the Claude config folder in $HOME."""
    if env.get("CLAUDE_CONFIG_DIR"):
        return os.path.join(env["CLAUDE_CONFIG_DIR"], "rules")
    if env.get("HOME"):
        return os.path.join(env["HOME"], ".claude", "rules")
    raise NotRemoved("neither CLAUDE_CONFIG_DIR nor HOME is set")


def leftover(rules: str) -> list[str]:
    """The names of the leftover links in rules, sorted; no folder holds none, an unreadable one raises."""
    try:
        names = os.listdir(rules)
    except FileNotFoundError:
        return []
    except OSError as error:
        raise NotRemoved(f"could not read the rules folder {rules}: {error.strerror}") from None
    return sorted(name for name in names if name.startswith(PREFIX) and name.endswith(".md")
                  and _made_by_flights(os.path.join(rules, name), name[len(PREFIX):]))


def _made_by_flights(path: str, rule: str) -> bool:
    """Whether path is a symlink to `.../rules/{rule}`."""
    if not os.path.islink(path):
        return False
    try:
        target = os.readlink(path)
    except FileNotFoundError:
        return False  # removed since the listing
    except OSError as error:
        raise NotRemoved(f"could not read the link {path}: {error.strerror}") from None
    return os.path.basename(target) == rule and os.path.basename(os.path.dirname(target)) == "rules"


def remove(rules: str) -> list[str]:
    """Every leftover link removed; the names that went. NotRemoved names the first step that failed."""
    removed = []
    for name in leftover(rules):
        path = os.path.join(rules, name)
        try:
            os.unlink(path)
        except FileNotFoundError:
            continue  # a chat starting at the same moment removed it first and says so
        except OSError as error:
            gone = f"; removed before it: {', '.join(removed)}" if removed else ""
            raise NotRemoved(f"could not remove {path}: {error.strerror}{gone}") from None
        removed.append(name)
    return removed
