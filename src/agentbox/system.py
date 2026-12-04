"""Administrator control of the dedicated Agentbox systemd user instance."""

import fcntl
import os
import pwd
import subprocess
from pathlib import Path

from .errors import AgentboxError
from .settings import load_settings

LOCK = Path("/run/agentbox-system.lock")
SERVICE_USER = "agentbox"
SERVICE_HOME = "/var/lib/agentbox"
SYSTEMCTL = "/usr/bin/systemctl"
LOGINCTL = "/usr/bin/loginctl"
USER_UNITS = ("docker.service", "agentbox-watch.service")


def _service_uid():
    settings = load_settings()
    try:
        account = pwd.getpwnam(SERVICE_USER)
    except KeyError:
        raise AgentboxError("Agentbox service account is missing") from None
    if (
        account.pw_uid in (0, settings.get("operator_uid"))
        or account.pw_uid != settings.get("service_uid")
        or account.pw_dir != SERVICE_HOME
        or settings.get("home") != SERVICE_HOME
    ):
        raise AgentboxError("Agentbox service account does not match the installation")
    return account.pw_uid


def _run(*arguments, uid=None):
    command = " ".join(arguments)
    if uid is not None:
        arguments = (
            "/usr/sbin/runuser",
            "-u",
            SERVICE_USER,
            "--",
            "/usr/bin/env",
            "-i",
            "PATH=/usr/bin:/bin",
            f"HOME={SERVICE_HOME}",
            f"XDG_RUNTIME_DIR=/run/user/{uid}",
            f"DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/{uid}/bus",
            *arguments,
        )
    try:
        result = subprocess.run(
            arguments,
            env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=180,
        )
    except subprocess.TimeoutExpired:
        raise AgentboxError(f"{command} timed out") from None
    except OSError as exc:
        raise AgentboxError(f"Could not run {command}: {exc.strerror}") from None
    if result.returncode:
        detail = result.stderr.strip()
        raise AgentboxError(f"{command} failed" + (f": {detail}" if detail else ""))


def _up(uid, unit):
    _run(LOGINCTL, "enable-linger", SERVICE_USER)
    _run(SYSTEMCTL, "start", unit)
    _run(SYSTEMCTL, "--user", "start", *USER_UNITS, uid=uid)
    for service in USER_UNITS:
        _run(SYSTEMCTL, "--user", "is-active", "--quiet", service, uid=uid)


def _down(unit):
    errors = []
    for command in ((LOGINCTL, "disable-linger", SERVICE_USER), (SYSTEMCTL, "stop", unit)):
        try:
            _run(*command)
        except AgentboxError as exc:
            errors.append(str(exc))
    if errors:
        raise AgentboxError("; ".join(errors))


def manage(operation):
    if os.geteuid() != 0:
        raise AgentboxError(
            f"Run sudo abx system {operation} as an administrator", code="permission_denied"
        )
    uid = _service_uid()
    unit = f"user@{uid}.service"
    with os.fdopen(os.open(LOCK, os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if operation == "up":
            _up(uid, unit)
        else:
            _down(unit)
    return {"status": operation}
