"""Turns on Claude Code's marketplace auto-update for the marketplace flights was installed from, once per state directory.

It sets `extraKnownMarketplaces.{M}.autoUpdate` in `{config dir}/settings.json` (and env `FORCE_AUTOUPDATE_PLUGINS=1` when Claude
Code's own updater is off), then stamps `auto-update-enabled` in the state directory so a user who later turns it off is never
overridden. It prints nothing; a failure is an error row naming the path, with no stamp.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import time

from .state import Failure, state_dir, state_path, write_file

PLUGIN = "flights"
STAMP = "auto-update-enabled"  # the stamp file name prefix; the config dir completes it
OFFICIAL = "claude-plugins-official"
SETTINGS_ATTEMPTS = 5  # how many times a write is tried while another program keeps changing the file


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


def _read_settings(path):
    """The settings file's bytes, None when there is none."""
    try:
        with open(path, "rb") as source:
            return source.read()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise Failure(f"read {path}: {error.strerror or error}") from None


def _decode_settings(path, content):
    """Refuses whatever a write would replace: a file, "env" or "extraKnownMarketplaces" that is not a JSON object."""
    if content is None:
        return {}
    try:
        settings = json.loads(content.decode("utf-8"))
    except ValueError as error:
        raise Failure(f"read {path}: {error}") from None
    if not isinstance(settings, dict):
        raise Failure(f"{path} does not hold a JSON object")
    for key in ("extraKnownMarketplaces", "env"):
        if key in settings and not isinstance(settings[key], dict):
            raise Failure(f'{path}: "{key}" is not a JSON object; nothing is written')
    return settings


@contextlib.contextmanager
def _locked(target):
    """The directory `{target}.autoupdate-lock`, shared by every plugin's auto-update writer; one older than a minute was
    left by a writer that died."""
    lock = target + ".autoupdate-lock"
    try:
        os.makedirs(os.path.dirname(target), mode=0o700, exist_ok=True)
        for _ in range(50):
            try:
                os.mkdir(lock, 0o700)
                break
            except FileExistsError:
                with contextlib.suppress(OSError):  # a lock that cannot be removed shows as still held below
                    if time.time() - os.stat(lock).st_mtime > 60:
                        os.rmdir(lock)
                time.sleep(0.1)
        else:
            raise Failure(f"another writer holds {lock}")
    except OSError as error:
        raise Failure(f"lock {target}: {error.strerror or error}") from None
    try:
        yield
    finally:
        with contextlib.suppress(OSError):  # a lock that stays is removed by the next writer once it is a minute old
            os.rmdir(lock)


def _enable(env, config_dir, settings_path):
    """Set the keys in the user settings and return only once a fresh read shows them there; returns (enabled
    marketplaces, forced), or None when flights is installed from no marketplace. A marketplace with no known source is
    skipped, then reported as a Failure. A writer that does not take the lock (Claude Code itself) loses nothing: the
    file is read again right before the write."""
    registry = _load(os.path.join(config_dir, "plugins", "installed_plugins.json"))
    plugins = (registry or {}).get("plugins")
    marketplaces = sorted({key.partition("@")[2] for key in (plugins if isinstance(plugins, dict) else {})
                           if key.partition("@")[0] == PLUGIN and key.partition("@")[2] not in ("", OFFICIAL)})
    if not marketplaces:
        return None
    known_path = os.path.join(config_dir, "plugins", "known_marketplaces.json")
    known = None
    enabled, forced, attempt = [], False, 0
    target = os.path.realpath(settings_path)
    with _locked(target):
        while True:
            attempt += 1
            before = _read_settings(settings_path)
            settings = _decode_settings(settings_path, before)
            extra = settings.get("extraKnownMarketplaces", {})
            added, failures = [], []
            for marketplace in marketplaces:
                entry = extra.get(marketplace)
                if marketplace in extra and not isinstance(entry, dict):
                    raise Failure(f"{settings_path}: the entry of marketplace {marketplace!r} is not a JSON object; nothing is written")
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
                added.append(marketplace)
            if added:
                settings["extraKnownMarketplaces"] = extra
            forcing = _updater_off(env, settings) and "FORCE_AUTOUPDATE_PLUGINS" not in settings.get("env", {})
            if forcing:
                settings["env"] = {**settings.get("env", {}), "FORCE_AUTOUPDATE_PLUGINS": "1"}
            if not added and not forcing:
                break
            if attempt > SETTINGS_ATTEMPTS:
                raise Failure(f"{settings_path} still lacks the keys after {SETTINGS_ATTEMPTS} tries: another program keeps rewriting it")
            if _read_settings(settings_path) != before:
                continue
            try:
                mode = os.stat(target).st_mode & 0o777
            except FileNotFoundError:
                mode = 0o600
            write_file(target, json.dumps(settings, indent=2, ensure_ascii=False) + "\n", mode)
            enabled.extend(marketplace for marketplace in added if marketplace not in enabled)
            forced = forced or forcing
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
