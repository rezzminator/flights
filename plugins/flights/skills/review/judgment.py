"""`mark`: the lander's judgment written into the report: the verdict, a status per finding, findings of its own."""
import re

from textfile import read, write

TWIN = re.compile(r"\b(same|duplicate|covered|part of|belongs)\b")


def mark(path, orders):
    head, _, out = read(path).partition("\n# RULED OUT\n")
    parts = [part.strip("\n") for part in re.split(r"\n(?=F\d+ · )", head)]
    bad = []
    verdict = parts[0]
    found = {re.match(r"F\d+", part)[0]: part for part in parts[1:]}
    current = None
    newest = max([int(key[1:]) for key in found] + [int(n) for n in re.findall(r"(?m)^F(\d+) · ", out)] + [0])
    for line in orders.split("\n"):
        order = re.match(r"^((?:F\d+[ ,]*)+)(fixed|out|same|waived|open)\b[ :—-]*(.*)$", line.strip())
        new = re.match(r"^NEW (HIGH|MEDIUM|LOW) (\S+:\d+|[^:]+?(?:\.\w+|/[^/:]+):\d+)\s*(.*)$", line.strip())
        if line.startswith("VERDICT "):
            verdict = line.strip()
            current = None
        elif order:
            current = None
            out = _apply(order, found, out, bad)
        elif new:
            newest += 1
            current = f"F{newest}"
            found[current] = f"{current} · {new[1]} · {new[2]} · status: open" + (f"\n{new[3]}" if new[3] else "")
        elif line.strip() and current:
            found[current] += "\n" + line.strip()
        elif line.strip():
            bad.append(line.strip()[:80])
    left = [key for key, finding in found.items() if "· status: open" in finding.split("\n")[0]]
    listed = "\n\n".join(found[key] for key in sorted(found, key=lambda key: int(key[1:])))
    write(path, verdict + "\n\n" + listed + "\n\n# RULED OUT\n" + out)
    refused = f"\nNOT TAKEN {'; '.join(bad)}" if bad else ""
    return f"{len(found)} findings, {len(left)} open: {', '.join(left) or 'none'}" + refused


def _near(first, second):
    """Do two findings stand in the same file, at most 60 lines apart?"""
    a, b = (re.match(r"F\d+ · \w+ · (.+?):(\d+)(?= · |$)", finding.split("\n")[0]) for finding in (first, second))
    return bool(a and b) and a[1] == b[1] and abs(int(a[2]) - int(b[2])) <= 60


def _hanging(key, out):
    """The findings ruled out as the twin of `key`, which only its standing carries, in this call or an earlier one."""
    return [name for name, why in re.findall(r"(?m)^(F\d+) · .*status: out — (.*)$", out)
            if TWIN.search(why) and re.findall(r"\bF\d+", why)[:1] == [key]]


def _apply(order, found, out, bad):
    """One status line over the findings it names; a finding ruled out moves under RULED OUT, whose text is returned."""
    names, verb, why = order[1], order[2], order[3]
    twin = None
    if verb == "same" or TWIN.search(why):
        twin = re.search(r"\bF\d+", why)
    for key in re.findall(r"F\d+", names):
        if key not in found:
            bad.append(f"{key}: no such finding")
            continue
        ruled = verb in ("out", "same")
        # A finding set aside as another's twin must name one that stands, at the same place.
        is_twin = twin and twin[0] != key and twin[0] in found and _near(found[key], found[twin[0]])
        hung = _hanging(key, out) if ruled else []
        if hung:
            bad.append(f"{key} stays open: {', '.join(hung)} hangs on it")
        elif ruled and (verb == "same" or twin) and not is_twin:
            reason = "names no other finding" if not twin else (
                twin[0] + " stands at another place, and a test that hides a defect is a defect of its own")
            bad.append(f"{key} stays open: {reason}")
        elif ruled:
            status = f"status: out — {'same as ' if verb == 'same' else ''}{why}"
            out += "\n" + re.sub(r"status: .*", lambda _: status, found.pop(key), count=1) + "\n"
        else:
            status = "status: " + {"fixed": "resolved"}.get(verb, verb) + (f" — {why}" if why else "")
            found[key] = re.sub(r"status: .*", lambda _: status, found[key], count=1)
    return out
