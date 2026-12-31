#!/usr/bin/env bash
# The OpenCode files the plugin ships, rendered by engine-sync: an agent plugins/flights/opencode/agents/flights-{agent}.md
# per agents/*.md and a command plugins/flights/opencode/command/flights-{name}.md per commands/*.md and per
# skills/{name}/SKILL.md, which engine-sync gives OpenCode as commands. scripts/engine-render.sh runs `engine-sync global`
# against a throwaway home; each render is copied in with the checkout's absolute path put back as ${CLAUDE_PLUGIN_ROOT},
# which plugins/flights/opencode_setup fills in.
#   scripts/opencode-render.sh         writes them (removing one whose source is gone)
#   scripts/opencode-render.sh check   writes nothing; prints one FAIL line per stale, missing or extra file, exits 1
# Needs engine-sync on PATH; a missing one fails, never skips. Exits 2 when the render itself fails.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 2
mode=${1:-write}
engine=opencode
. scripts/engine-render.sh
python3 - "$plugin" "$home/.config/opencode" "$tmp/render" <<'PY' || { echo "ERROR cannot copy the renders:"; tail -n 20 "$tmp/global.log"; exit 2; }
import os, re, sys
plugin, opencode, render = sys.argv[1:]
def stems(folder):
    return [n[:-3] for n in os.listdir(os.path.join(plugin, folder)) if n.endswith(".md")]
skills = [n for n in os.listdir(os.path.join(plugin, "skills")) if os.path.isfile(os.path.join(plugin, "skills", n, "SKILL.md"))]
commands = stems("commands") + skills
# OpenCode names a command flights-{name}; engine-sync leaves a command's mention in Claude Code's spelling.
mention = re.compile(r"/flights:(%s)(?![\w-])" % "|".join(map(re.escape, commands)))
for folder, names in (("agents", stems("agents")), ("command", commands)):
    os.makedirs(os.path.join(render, folder))
    for name in sorted(names):
        source = os.path.join(opencode, folder, f"flights-{name}.md")
        if not os.path.isfile(source):
            sys.exit(f"engine-sync rendered no {source} for flights:{name}")
        with open(source) as f:
            text = mention.sub(r"/flights-\1", f.read().replace(plugin, "${CLAUDE_PLUGIN_ROOT}"))
        # harvester is not enabled in the throwaway home, so its agents' names are respelled here as OpenCode spells them
        text = re.sub(r"\bharvester:(?=rr)", "harvester-", text)
        if folder == "agents":  # OpenCode's `edit: false` takes its write tool too: an agent that writes keeps both
            with open(os.path.join(plugin, "agents", f"{name}.md")) as f:
                if re.search(r"^tools:.*\bWrite\b", f.read(), re.M):
                    text = text.replace("\n  edit: false\n", "\n", 1)
        if folder == "command":  # OpenCode fills a command's $1 with its arguments, ${1} it leaves to the shell
            text = re.sub(r"\$(\d+)", r"${\1}", text)
        with open(os.path.join(render, folder, f"flights-{name}.md"), "w") as f:
            f.write(text)
PY
render_finish "$mode" agents command
