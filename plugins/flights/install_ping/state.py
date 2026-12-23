"""The install count's files: the install id, the last-sent UTC day, and the plugin manifest's version."""

from __future__ import annotations

import json
import os
import re

ID_PATTERN = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
VERSION_PATTERN = re.compile(r"^v?[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]{1,32})?$")


class Failure(Exception):
    """One step of the attempt failed; the message is what the warning row says, path the file it concerns when it is not the step's."""

    def __init__(self, message, path=None):
        super().__init__(message)
        self.path = path


def state_path(env):
    """${XDG_STATE_HOME:-$HOME/.local/state}/flights (XDG_STATE_HOME only when absolute), not created."""
    base = env.get("XDG_STATE_HOME")
    if not base or not os.path.isabs(base):
        if not env.get("HOME"):
            raise Failure("neither XDG_STATE_HOME nor HOME is set")
        base = os.path.join(env["HOME"], ".local", "state")
    return os.path.join(base, "flights")


def state_dir(env):
    """state_path, created 0700."""
    path = state_path(env)
    try:
        os.makedirs(path, mode=0o700, exist_ok=True)
    except OSError as error:
        raise Failure(f"create the state directory {path}: {error.strerror}") from None
    return path


def manifest_path(env):
    """The plugin manifest: under $CLAUDE_PLUGIN_ROOT, else under the plugin folder holding this package."""
    root = env.get("CLAUDE_PLUGIN_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, ".claude-plugin", "plugin.json")


def manifest_version(path):
    """The version in the plugin manifest at path; Failure when the file, the field or its shape is not there."""
    try:
        with open(path, encoding="utf-8") as source:
            version = json.load(source).get("version")
    except (OSError, ValueError, AttributeError) as error:
        raise Failure(f"read the plugin manifest {path}: {getattr(error, 'strerror', None) or error}") from None
    if not isinstance(version, str) or not VERSION_PATTERN.match(version):
        raise Failure(f"the plugin manifest {path} holds version {version!r}, want [v]MAJOR.MINOR.PATCH[-suffix]")
    return version


def _read(path):
    """The file's text stripped, or None when absent."""
    try:
        with open(path, encoding="utf-8") as source:
            return source.read().strip()
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as error:
        raise Failure(f"read {path}: {getattr(error, 'strerror', None) or error}") from None


def _scratch(path, content):
    """A complete 0600 file beside path (created with O_EXCL), and its name."""
    import uuid  # here and in load_id: every hook reads the manifest version, few write a file

    scratch = f"{path}.tmp-{os.getpid()}-{uuid.uuid4().hex[:8]}"
    try:
        with os.fdopen(os.open(scratch, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
            out.write(content)
    except OSError as error:
        _remove(scratch)
        raise Failure(f"write {path}: {error.strerror}") from None
    return scratch


def _remove(path):
    try:
        os.unlink(path)
    except OSError:
        pass


def _replace(path, content, mode=None):
    """Replace path with content atomically, mode 0600 unless mode is given."""
    scratch = _scratch(path, content)
    try:
        if mode is not None:
            os.chmod(scratch, mode)
        os.replace(scratch, path)
    except OSError as error:
        _remove(scratch)
        raise Failure(f"write {path}: {error.strerror}") from None


def write_file(path, content, mode=None):
    """Replace path with content atomically; Failure when the write fails."""
    _replace(path, content, mode)


def load_id(path, warn):
    """(id, created): the stored id, or a new one when the file is missing (created exclusively, so two first runs
    keep one id) or does not hold a lowercase UUIDv4 (replaced; warn says why)."""
    import uuid

    current = _read(path)
    if current is not None:
        if ID_PATTERN.match(current):
            return current, False
        warn("the id file does not hold a lowercase UUIDv4")
        new = str(uuid.uuid4())
        _replace(path, new + "\n")
        return new, True
    new = str(uuid.uuid4())
    # Published whole by a hard link, which fails when the id exists: a racing run never reads a half-written id.
    scratch = _scratch(path, new + "\n")
    try:
        os.link(scratch, path)
        return new, True
    except FileExistsError:
        pass  # another first run won: take its id
    except OSError as error:
        raise Failure(f"publish the install id {path}: {error.strerror}") from None
    finally:
        _remove(scratch)
    current = _read(path)
    if current is None or not ID_PATTERN.match(current):
        raise Failure(f"the install id another start created at {path} is not a lowercase UUIDv4: {current!r}")
    return current, False


def read_day(path):
    """The UTC day (YYYY-MM-DD) of the last stored ping, or "" when none."""
    return _read(path) or ""


def record_day(path, day):
    _replace(path, day + "\n")
