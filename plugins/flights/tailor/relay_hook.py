"""PreToolUse hook of a replay's relay chat, run as `python3 -I -B relay_hook.py FOLDER`: the relay's one Agent call becomes the
recorded job, and every other call of the relay is refused. FOLDER/job.json holds what the call is to say. A sub-agent's calls,
which carry an agent_id, pass untouched."""
import json
import os
import sys


def answer(folder, payload):
    if payload.get("agent_id"):
        return None
    if payload.get("tool_name") not in ("Agent", "Task"):
        return {"permissionDecision": "deny", "permissionDecisionReason": "This chat only calls Agent, once."}
    with open(os.path.join(folder, "job.json"), encoding="utf-8") as handle:
        job = json.load(handle)
    try:
        os.close(os.open(os.path.join(folder, "called"), os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except FileExistsError:
        return {"permissionDecision": "deny", "permissionDecisionReason": "Agent has been called already. Answer DONE."}
    return {"permissionDecision": "allow", "updatedInput": {"description": "job", **job}}


if __name__ == "__main__":
    try:
        said = answer(sys.argv[1], json.load(sys.stdin))
    except Exception as error:  # a call this hook cannot fill in must never reach a paid agent
        said = {"permissionDecision": "deny", "permissionDecisionReason": f"The replay's hook failed: {type(error).__name__}: {error}. Answer FAILED."}
    if said:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", **said}}))
