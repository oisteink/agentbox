"""Install-wide lifecycle through the public administrator CLI in the VM."""

import pwd
import subprocess

from conftest import cli
from test_sessions import spawn, wait_for


def run(*arguments):
    return subprocess.check_output(arguments, text=True, timeout=400).strip()


def system(operation):
    return run("sudo", "-n", "/usr/local/bin/abx", "system", operation)


def linger():
    return run("loginctl", "show-user", "agentbox", "--property=Linger", "--value")


def test_system_lifecycle(lab):
    directory, path = lab.mount()
    volume = lab.volume()
    name, config = lab.configuration(
        directory,
        mounts=[
            {"source": directory, "target": "/workspace"},
            {"source": volume, "target": "/data"},
        ],
    )
    uid = pwd.getpwnam("agentbox").pw_uid
    unit = f"user@{uid}.service"
    rootful = run("systemctl", "show", "--property=ActiveState,InvocationID", "docker.service")
    job = spawn(
        config,
        keep=True,
        command=[
            "sh",
            "-ec",
            "touch /container-data /data/volume-data /workspace/directory-data; exec sleep 600",
        ],
    )
    try:
        wait_for(lambda: (path / "directory-data").exists())
        resources = lab.state(name)["resources"]
        assert lab.state(name)["runtime"]["keep_running"]
        assert "sudo abx system down" in cli("system", "down", check=False).stderr
        assert linger() == "yes"

        for _ in range(2):
            assert system("down") == "status: down"
            assert run("systemctl", "show", "--property=ActiveState", "--value", unit) == "inactive"
        job.communicate(timeout=30)
        assert job.returncode != 0
        # logind may collect the user record after shutdown, so inspect its persistent marker.
        subprocess.run(
            ["sudo", "-n", "test", "!", "-e", "/var/lib/systemd/linger/agentbox"], check=True
        )

        for _ in range(2):
            assert system("up") == "status: up"
            assert linger() == "yes"
        for role in ("agent", "proxy"):
            running = lab.docker(
                "inspect", "--format", "{{.State.Running}}", resources[role]
            ).stdout
            assert running.strip() == "false"
        assert (
            run("systemctl", "show", "--property=ActiveState,InvocationID", "docker.service")
            == rootful
        )

        cli(
            "exec",
            str(config),
            "--keep-running",
            "--",
            "sh",
            "-ec",
            "test -f /container-data && test -f /data/volume-data && test -f /workspace/directory-data",
        )
        assert lab.state(name)["resources"]["agent"] == resources["agent"]
    finally:
        system("up")  # Restore Docker before the lab fixture removes environment resources.
        if job.poll() is None:
            cli("stop", name, check=False)
            job.communicate(timeout=30)
