import json
import subprocess
from types import SimpleNamespace

import pytest

from agentbox import cli, system


@pytest.fixture
def admin(monkeypatch, tmp_path):
    monkeypatch.setattr(system.os, "geteuid", lambda: 0)
    monkeypatch.setattr(system, "LOCK", tmp_path / "lock")
    monkeypatch.setattr(
        system,
        "load_settings",
        lambda: {"home": "/var/lib/agentbox", "service_uid": 1234, "operator_uid": 1235},
    )
    monkeypatch.setattr(
        system.pwd,
        "getpwnam",
        lambda name: SimpleNamespace(pw_uid=1234, pw_dir="/var/lib/agentbox"),
    )
    commands = []

    def run(arguments, **kwargs):
        commands.append(arguments)
        assert kwargs["env"] == {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
        return subprocess.CompletedProcess(arguments, 0, "", "")

    monkeypatch.setattr(system.subprocess, "run", run)
    return commands


@pytest.mark.parametrize("operation", ["up", "down"])
def test_system_requires_root_before_reading_settings(operation, monkeypatch, capsys):
    monkeypatch.setattr(system.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(system, "load_settings", lambda: pytest.fail("read settings"))
    monkeypatch.setattr("sys.argv", ["abx", "system", operation])
    with pytest.raises(SystemExit) as error:
        cli.main()
    assert error.value.code == 2
    assert f"sudo abx system {operation}" in capsys.readouterr().err


@pytest.mark.parametrize(
    "uid, home", [(0, "/var/lib/agentbox"), (1234, "/tmp"), (1235, "/var/lib/agentbox")]
)
def test_system_validates_account_before_touching_systemd(uid, home, admin, monkeypatch):
    monkeypatch.setattr(
        system.pwd, "getpwnam", lambda name: SimpleNamespace(pw_uid=uid, pw_dir=home)
    )
    with pytest.raises(system.AgentboxError, match="does not match"):
        system.manage("down")
    assert admin == []
    assert not system.LOCK.exists()


def test_system_up_starts_and_checks_both_user_units(admin, monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["abx", "system", "up", "--json"])
    cli.main()
    assert json.loads(capsys.readouterr().out)["data"] == {"status": "up"}
    login, start_user, start_units, docker_active, watch_active = admin
    assert login == ("/usr/bin/loginctl", "enable-linger", "agentbox")
    assert start_user == ("/usr/bin/systemctl", "start", "user@1234.service")
    user_prefix = (
        "/usr/sbin/runuser",
        "-u",
        "agentbox",
        "--",
        "/usr/bin/env",
        "-i",
        "PATH=/usr/bin:/bin",
        "HOME=/var/lib/agentbox",
        "XDG_RUNTIME_DIR=/run/user/1234",
        "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1234/bus",
        "/usr/bin/systemctl",
        "--user",
    )
    assert start_units == (*user_prefix, "start", "docker.service", "agentbox-watch.service")
    assert docker_active == (*user_prefix, "is-active", "--quiet", "docker.service")
    assert watch_active == (*user_prefix, "is-active", "--quiet", "agentbox-watch.service")


def test_system_down_still_stops_user_if_disabling_linger_fails(admin, monkeypatch, capsys):
    def run(arguments, **kwargs):
        admin.append(arguments)
        failed = arguments[0] == "/usr/bin/loginctl"
        return subprocess.CompletedProcess(arguments, int(failed), "", "logind unavailable")

    monkeypatch.setattr(system.subprocess, "run", run)
    monkeypatch.setattr("sys.argv", ["abx", "--json", "system", "down"])
    with pytest.raises(SystemExit) as error:
        cli.main()
    assert error.value.code == 0  # JSON reports operation failures in the terminal frame.
    frame = json.loads(capsys.readouterr().out)
    assert frame["ok"] is False
    assert "logind unavailable" in frame["error"]["message"]
    assert admin == [
        ("/usr/bin/loginctl", "disable-linger", "agentbox"),
        ("/usr/bin/systemctl", "stop", "user@1234.service"),
    ]
