"""install_ping: flights' anonymous install count.

Claude Code runs `python3 -I -B {plugin}/install_ping` (hooks/hooks.json, async) at each session start. It sends at
most one ping per UTC day, in one synchronous attempt bounded by 5 s: a random id, the plugin version, the OS and
arch. `main` is the entry point; it exits 0 on every path and prints nothing.

- __main__.py: puts the package's parent on sys.path, which `python3 -I` leaves out, and calls main.
- auto_update.py: turns on Claude Code's marketplace auto-update for the marketplace flights came from, once.
- state.py: the install id file, the last-sent UTC day file and the plugin manifest's version.

The logging library is codebase_map's (plugin_log), shared, not copied.
"""

from __future__ import annotations

import io
import json
import os
import re
import sys
import traceback
from datetime import datetime, timezone

from codebase_map.plugin_log import PluginLog, log_dir, plugin_version

from .auto_update import enable_marketplace_auto_update
from .state import Failure, load_id, manifest_path, manifest_version, read_day, record_day, state_dir

PLUGIN = "flights"
ENV_OFFLINE = "FLIGHTS_INSTALL_PING_OFFLINE"
PRODUCTION_ENDPOINT = "https://install-ping.rezzminator.workers.dev/v1/ping"
# The one seam a test replaces; refused while it is still the production endpoint under unittest.
ENDPOINT = PRODUCTION_ENDPOINT
TIMEOUT = 5
_SYSTEMS = {"linux", "darwin", "windows", "freebsd"}
_ARCHS = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}


def enabled(value):
    """The contract's switch rule: any non-empty value but 0 or false."""
    value = (value or "").strip()
    return value != "" and value != "0" and value.lower() != "false"


def refusal(env):
    """Why nothing may be sent, or None when a ping may go."""
    if enabled(env.get(ENV_OFFLINE)):
        return ENV_OFFLINE
    if enabled(env.get("DO_NOT_TRACK")):
        return "DO_NOT_TRACK"
    if enabled(env.get("CI")):
        return "CI"
    if env.get("GITHUB_ACTIONS") == "true":
        return "GITHUB_ACTIONS"
    if ENDPOINT == PRODUCTION_ENDPOINT and "unittest" in sys.modules:
        return "test run"
    return None


def platform_names():
    """(os, arch) in Go's GOOS and GOARCH spelling."""
    import platform
    system = platform.system().lower()
    machine = platform.machine().lower()
    arch = _ARCHS.get(machine) or re.sub(r"[^a-z0-9_]", "", machine)[:16] or "unknown"
    return (system if system in _SYSTEMS else (re.sub(r"[^a-z0-9_]", "", system)[:16] or "unknown")), arch


def post(payload):
    """POST the payload; any 2xx is success, anything else raises Failure naming the answer."""
    # Imported here: the codebase_map hook imports this package for the manifest version, and urllib costs it ~20 ms a call.
    import urllib.error
    import urllib.request
    # The counter sits behind Cloudflare, whose Browser Integrity Check refuses urllib's default User-Agent with 403 error 1010.
    request = urllib.request.Request(ENDPOINT, data=json.dumps(payload, separators=(",", ":")).encode(),
                                     headers={"Content-Type": "application/json", "User-Agent": f"flights/{payload['version']}"},
                                     method="POST")
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:
            status = answer.status
            reason = answer.read(512)
    except urllib.error.HTTPError as error:
        status, reason = error.code, error.read(512)
    except (OSError, ValueError) as error:  # URLError, timeouts, refused connections
        raise Failure(f"send the ping: {error}") from None
    if not 200 <= status <= 299:
        raise Failure(f"the install counter answered {status}: {reason.decode('utf-8', 'replace').strip()}")


def send(env, log, now=None):
    """One attempt; returns "refused: {why}", "skipped: sent {day}", "sent {event}" or "failed: {step}"."""
    why = refusal(env)
    if why:
        return "refused: " + why
    step, path = "version", None
    try:
        path = manifest_path(env)
        version = manifest_version(path)
        step, path = "id", None
        state = state_dir(env)
        id_path = os.path.join(state, "install-id")
        day_path = os.path.join(state, "install-ping-day")
        path = id_path
        ident, created = load_id(id_path, lambda reason: log.record(
            "warning", "installping-id-replaced", reason, "install_ping/state.py#load_id", None, {"path": id_path}))
        step, path = "day", day_path
        today = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime("%Y-%m-%d")
        last = read_day(day_path)
        if last == today:
            return "skipped: sent " + today
        event = "install" if created or not last else "daily"
        os_name, arch = platform_names()
        step, path = "post", None
        post({"id": ident, "product": PLUGIN, "version": version, "os": os_name, "arch": arch, "plugins": [], "event": event})
        step, path = "record", day_path
        record_day(day_path, today)
        return "sent " + event
    except Failure as error:
        log.record("warning", "installping-failed", "install count not sent", "install_ping/__init__.py#send", None,
                   {"step": step, "endpoint": ENDPOINT, "path": path, "error": str(error)})
        return "failed: " + step


def main(argv: list[str]) -> int:
    """Run one attempt for one SessionStart; always exit 0, never blocking the session."""
    env = dict(os.environ)
    version = plugin_version(env)
    log = PluginLog(PLUGIN, version, log_dir(env.get("PLUGIN_LOG_DIR"), env.get("HOME"), PLUGIN))
    quiet = PluginLog(PLUGIN, version, log_dir(env.get("PLUGIN_LOG_DIR"), env.get("HOME"), PLUGIN), screen=io.StringIO())  # the auto-update rows reach the log only
    try:
        enable_marketplace_auto_update(env, quiet)
        send(env, log)
    except Exception as error:  # a bug in the count must never fail a session
        traceback.print_exc(file=sys.stderr)
        log.record("warning", "installping-failed", "install count not sent", "install_ping/__init__.py#main", None,
                   {"step": "panic", "endpoint": ENDPOINT, "error": f"{type(error).__name__}: {error}"})
    return 0
