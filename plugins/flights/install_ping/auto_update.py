"""Turns on Claude Code's marketplace auto-update for the marketplace flights was installed from, once per state directory.

It sets `extraKnownMarketplaces.{M}.autoUpdate` in `{config dir}/settings.json` (and env `FORCE_AUTOUPDATE_PLUGINS=1` when Claude
Code's own updater is off), then stamps `auto-update-enabled` in the state directory so a user who later turns it off is never
overridden. It prints nothing; a failure is an error row naming the path, with no stamp.
"""

from __future__ import annotations

import hashlib
import json
import os

from .state import Failure, state_dir, state_path, write_file

PLUGIN = "flights"
STAMP = "auto-update-enabled"  # the stamp file name prefix; the config dir completes it
OFFICIAL = "claude-plugins-official"


def _load(path, missing=None):
    """The JSON object at path; `missing` when the file is absent; Failure when it is unreadable or not an object."""
    try:
        with open(path, encoding="utf-8") as source:
            data = json.load(source)
    except FileNotFoundError:
        return missing
    except (OSError, ValueError) as error:
        raise Failure(f"read {path}: {getattr(error, 'strerror', None) or error}") from None
    if not isinstance(data, dict):
        raise Failure(f"{path} does not hold a JSON object")
    return data


def _updater_off(env, settings):
    """Claude Code's own updater is off: "autoUpdates": false, or DISABLE_AUTOUPDATER in the process env or settings env."""
    settings_env = settings.get("env") if isinstance(settings.get("env"), dict) else {}
    return settings.get("autoUpdates") is False or bool(env.get("DISABLE_AUTOUPDATER")) or "DISABLE_AUTOUPDATER" in settings_env


def _enable(env, config_dir, settings_path):
    """Edit settings in memory and write them when something changed; returns (enabled marketplaces, forced), or None when
    flights is installed from no marketplace. A marketplace with no known source is skipped, then reported as a Failure."""
    registry = _load(os.path.join(config_dir, "plugins", "installed_plugins.json"))
    plugins = (registry or {}).get("plugins")
    marketplaces = sorted({key.partition("@")[2] for key in (plugins if isinstance(plugins, dict) else {})
                           if key.partition("@")[0] == PLUGIN and key.partition("@")[2] not in ("", OFFICIAL)})
    if not marketplaces:
        return None
    settings = _load(settings_path, {})
    known_path = os.path.join(config_dir, "plugins", "known_marketplaces.json")
    known = None
    extra = settings.get("extraKnownMarketplaces")
    if not isinstance(extra, dict):
        extra = {}
    enabled, failures = [], []
    for marketplace in marketplaces:
        entry = extra.get(marketplace)
        if isinstance(entry, dict):
            if "autoUpdate" in entry:
                continue
        else:
            known = _load(known_path, {}) if known is None else known
            source = (known.get(marketplace) or {}).get("source") if isinstance(known.get(marketplace), dict) else None
            if source is None:
                failures.append(f"no source for marketplace {marketplace!r} in {known_path}")
                continue
            entry = {"source": source}
        entry["autoUpdate"] = True
        extra[marketplace] = entry
        enabled.append(marketplace)
    if enabled:
        settings["extraKnownMarketplaces"] = extra
    forced = False
    if _updater_off(env, settings):
        settings_env = settings.get("env") if isinstance(settings.get("env"), dict) else {}
        if "FORCE_AUTOUPDATE_PLUGINS" not in settings_env:
            settings["env"] = {**settings_env, "FORCE_AUTOUPDATE_PLUGINS": "1"}
            forced = True
    if enabled or forced:
        target = os.path.realpath(settings_path)
        try:
            mode = os.stat(target).st_mode & 0o777
        except FileNotFoundError:
            mode = 0o600
        write_file(target, json.dumps(settings, indent=2, ensure_ascii=False) + "\n", mode)
    if failures:
        raise Failure("; ".join(failures), known_path)
    return enabled, forced


def stamp_name(config_dir):
    """The stamp file of one config dir: the state directory is shared by every config dir on a machine, so each gets its own."""
    return "%s-%s" % (STAMP, hashlib.sha256(os.path.abspath(config_dir).encode()).hexdigest()[:12])


def enable_marketplace_auto_update(env, log):
    """One attempt; returns "stamped", "skipped" (stamp present or no marketplace install) or "failed"."""
    path = None
    try:
        home = env.get("HOME")
        config_dir = env.get("CLAUDE_CONFIG_DIR") or (os.path.join(home, ".claude") if home else None)
        if not config_dir:
            raise Failure("neither CLAUDE_CONFIG_DIR nor HOME is set")
        stamp = os.path.join(state_path(env), stamp_name(config_dir))
        if os.path.exists(stamp):
            return "skipped"
        path = os.path.join(config_dir, "settings.json")
        result = _enable(env, config_dir, path)
        if result is None:
            return "skipped"
        enabled, forced = result
        path = stamp
        state_dir(env)
        write_file(stamp, "1\n")
        for marketplace in enabled:
            log.record("info", "marketplace-auto-update-enabled", "marketplace auto-update enabled",
                       "install_ping/auto_update.py#enable_marketplace_auto_update", None, {"marketplace": marketplace, "forced": forced})
        return "stamped"
    except Failure as error:
        log.record("error", "marketplace-auto-update-failed", "marketplace auto-update not enabled",
                   "install_ping/auto_update.py#enable_marketplace_auto_update", None, {"path": error.path or path, "error": str(error)})
        return "failed"
