#!/usr/bin/env bash
# The Codex files the plugin ships, rendered by engine-sync: a role plugins/flights/codex/agents/flights-{agent}.toml
# per agents/*.md and a skill plugins/flights/codex/skills/{command}/SKILL.md per commands/*.md (Codex namespaces it
# flights:{command}). `engine-sync global` runs against a throwaway home whose Claude config enables this checkout's
# plugin; each render is copied in with the checkout's absolute path put back as ${CLAUDE_PLUGIN_ROOT}, which the
# Codex SessionStart hook (plugins/flights/codex_setup) fills in for a role and names in context for a skill.
#   scripts/codex-render.sh         writes them (removing one whose source is gone)
#   scripts/codex-render.sh check   writes nothing; prints one FAIL line per stale, missing or extra file, exits 1
# Needs engine-sync on PATH; a missing one fails, never skips. Exits 2 when the render itself fails.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 2
mode=${1:-write}
engine=codex
. scripts/engine-render.sh
# A command renders as a Codex skill, or as a prompt when it disables model invocation; both carry the same
# frontmatter and body. The skill takes the command's own name, and `$flights-{command}` becomes `$flights:{command}`.
python3 - "$plugin" "$home/codex" "$tmp/render" <<'PY' || { echo "ERROR cannot copy the renders:"; tail -n 20 "$tmp/global.log"; exit 2; }
import os, re, sys
plugin, codex, render = sys.argv[1:]
def stems(folder):
    return sorted(n[:-3] for n in os.listdir(os.path.join(plugin, folder)) if n.endswith(".md"))
def copy(source, target, commands):
    with open(source) as f:
        text = f.read().replace(plugin, "${CLAUDE_PLUGIN_ROOT}")
    # harvester is not enabled in the throwaway home, so its agents' names are respelled here as Codex spells them
    text = re.sub(r"\bharvester:(?=rr)", "harvester-", text)
    for c in commands:
        text = re.sub(rf"\$flights-{re.escape(c)}(?![\w-])", f"$flights:{c}", text)
        text = re.sub(rf"(?m)^name: flights-{re.escape(c)}$", f"name: {c}", text)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w") as f:
        f.write(text)
commands = stems("commands")
for a in stems("agents"):
    source = os.path.join(codex, "agents", f"flights-{a}.toml")
    if not os.path.isfile(source):
        sys.exit(f"engine-sync rendered no role for agents/{a}.md")
    copy(source, os.path.join(render, "agents", f"flights-{a}.toml"), commands)
for c in commands:
    sources = [os.path.join(codex, "skills", f"flights-{c}", "SKILL.md"), os.path.join(codex, "prompts", f"flights-{c}.md")]
    source = next((s for s in sources if os.path.isfile(s)), None)
    if source is None:
        sys.exit(f"engine-sync rendered no skill or prompt for commands/{c}.md")
    copy(source, os.path.join(render, "skills", c, "SKILL.md"), commands)
PY
render_finish "$mode" agents skills
