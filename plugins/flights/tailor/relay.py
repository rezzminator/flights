"""The relay: a chat on the cheapest model whose one Agent call starts the job's agent, so that the agent runs as the sub-agent
it is in real work, with its own model, effort and tools. relay_hook.py puts the recorded brief in; what the relay itself writes
or costs counts for nothing.
"""

from __future__ import annotations

import json
import os
import re
import shutil

from flight_log import read_meta

from . import agent_run, lane as lanes, results
from .sandbox import SHARED

MODEL = "haiku"
PROMPT = ("You do no work of your own. Call the Agent tool once, with subagent_type {agent!r}, description 'job' and prompt 'JOB' (a hook fills "
          "in the real one), and wait for its result. Then answer exactly DONE, whatever it returned; answer FAILED only when the call was refused "
          "or failed. Call nothing else, and never call it again.")
FAMILY = re.compile(r"claude-(?:[\d-]+-)?(opus|sonnet|haiku|fable|mythos)-")


def model_for(lane, arm: str, job: dict) -> str | None:
    """The model to name in the call: only for an agent whose definition pins none, which would run on the relay's; the recorded
    run's own then."""
    agent = lane.settings["standard"]
    file = lanes.agents_in(os.path.join(lane.arm(arm), "tree", ".claude", "agents")).get(agent) or lanes.agent_file(lane.root, agent)
    if file and lanes.frontmatter(file, "model") not in ("", "inherit") or not file and ":" in agent:
        return None
    family = FAMILY.search(job["model"])
    return family[1] if family else None


def call(lane, arm: str, job: dict, run: str) -> list[str]:
    """Writes the relay's files into the run and returns its command."""
    folder, seen = os.path.join(run, "tmp", "tailor", "relay"), f"{SHARED}/relay"
    os.makedirs(folder)
    shutil.copyfile(os.path.join(os.path.dirname(os.path.abspath(__file__)), "relay_hook.py"), os.path.join(folder, "relay_hook.py"))
    with open(os.path.join(lane.state, "jobs", job["id"], "brief.md"), encoding="utf-8", errors="surrogatepass") as handle:
        said = {"subagent_type": lane.settings["standard"], "prompt": handle.read()}
    model = model_for(lane, arm, job)
    if model:
        said["model"] = model
    settings = {"remoteControlAtStartup": False, "skipDangerousModePermissionPrompt": True,
                "env": {"PLUGIN_LOG_DIR": f"{SHARED}/logs", "DO_NOT_TRACK": "1"},  # a value in the user's settings would win over the process's
                "hooks": {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": f"python3 -I -B {seen}/relay_hook.py {seen}"}]}]}}
    for name, held in (("job.json", said), ("settings.json", settings)):
        with open(os.path.join(folder, name), "w", encoding="utf-8") as handle:
            json.dump(held, handle)
    return ["claude", "-p", PROMPT.format(agent=lane.settings["standard"]), "--model", MODEL, "--settings", f"{seen}/settings.json", "--strict-mcp-config",
            "--permission-mode", "bypassPermissions", "--output-format", "json"]


def outcome(transcripts: str, agent: str, relay_said: str) -> dict:
    """What became of the agent: {"why": None when it answered, else what went wrong, "answer", and what it and the agents it
    spawned cost}."""
    files = results.agent_files(transcripts)
    own = [path for path in files if (read_meta(path[: -len(".jsonl")] + ".meta.json") or {}).get("agentType") == agent]
    runs = [agent_run.read(path) for path in own]
    if not runs:
        return {**results.spent([]), "answer": "", "why": f"the relay never started the agent: {relay_said or 'it said nothing'}"}
    first = min(runs, key=lambda one: one.start_ms)
    cost = results.spent([first.path, *(path for path in files if path != first.path)])
    broken = next((one for one in (first, *(agent_run.read(path, {}) for path in files if path != first.path)) if one.ended == agent_run.API_ERROR), None)
    why = (f"API error: {broken.answer[:300]}" if broken else None if first.ended == agent_run.DONE else
           f"the agent never finished: {relay_said or 'the relay said nothing'}")
    return {**cost, "answer": first.answer, "why": why}
