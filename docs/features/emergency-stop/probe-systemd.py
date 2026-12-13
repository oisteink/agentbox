"""Disposable rootless/systemd probe; no Agentbox implementation or real tokens."""

import json
import os
import pwd
import shutil
import socket
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

assert socket.gethostname() == 'agentbox-lab'
assert os.getuid() == pwd.getpwnam('agentbox').pw_uid
uid = os.getuid()
env = {
    'PATH': '/usr/bin:/bin', 'HOME': '/var/lib/agentbox',
    'XDG_RUNTIME_DIR': f'/run/user/{uid}',
    'DBUS_SESSION_BUS_ADDRESS': f'unix:path=/run/user/{uid}/bus',
}
docker = ['/usr/bin/docker', '--host', f'unix:///run/user/{uid}/docker.sock']
ctl = ['/usr/bin/systemctl', '--user']
base = Path(tempfile.mkdtemp(prefix='abx-brake-probe-', dir='/var/lib/agentbox'))
base.chmod(0o777)
token = uuid.uuid4().hex[:12]
slices = [f'abxprobe{token}{role}.slice' for role in ('a', 'b')]
names = []
children = []
daemon_frozen = False


def run(args, *, check=True, timeout=10):
    result = subprocess.run(args, env=env, capture_output=True, text=True, timeout=timeout)
    if check and result.returncode:
        raise RuntimeError(f'{args[:3]}: {result.stderr}')
    return result


def prop(unit, key):
    return run([*ctl, 'show', '--property=' + key, '--value', unit]).stdout.strip()


def events(unit):
    path = Path('/sys/fs/cgroup') / prop(unit, 'ControlGroup').lstrip('/') / 'cgroup.events'
    return dict(line.split() for line in path.read_text().splitlines())


def wait(predicate, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(.02)
    raise RuntimeError('Probe timed out')


def launch(role, parent, *, user='0:0', pending=False):
    name = 'abxprobe-' + token + '-' + role
    names.append(name)
    command = [
        *docker, 'run', '-d', '--name', name, '--network', 'none',
        '--cap-drop=ALL', '--security-opt=no-new-privileges', '--read-only',
        '--cpus', '.5', '--memory', '64m', '--pids-limit', '16',
        '--cgroup-parent', parent, '--user', user,
        '--mount', f'type=bind,src={base},dst=/out',
        'debian:13-slim', 'sh', '-c',
        f'touch /out/{role}; while :; do printf x >> /out/{role}-counter; sleep .05; done',
    ]
    if pending:
        child = subprocess.Popen(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        children.append(child)
        return child
    return run(command).stdout.strip()


try:
    info = json.loads(run([*docker, 'info', '--format', '{{json .}}']).stdout)
    assert 'name=rootless' in info['SecurityOptions'] and info['CgroupDriver'] == 'systemd'
    run([*docker, 'pull', 'debian:13-slim'], timeout=120)
    for unit in slices:
        run([
            '/usr/bin/busctl', '--user', 'call', 'org.freedesktop.systemd1',
            '/org/freedesktop/systemd1', 'org.freedesktop.systemd1.Manager',
            'StartTransientUnit', 'ssa(sv)a(sa(sv))', unit, 'fail', '2',
            'Description', 's', 'Agentbox disposable brake probe',
            'StopWhenUnneeded', 'b', 'false', '0',
        ])
        run([*ctl, 'start', unit])
        assert prop(unit, 'ActiveState') == 'active'
    first = launch('first', slices[0])
    other = launch('other', slices[1], user='10001:10001')
    wait(lambda: (base / 'first-counter').exists() and (base / 'other-counter').exists())
    pid = int(run([*docker, 'inspect', '--format', '{{.State.Pid}}', first]).stdout)
    assert first in Path(f'/proc/{pid}/cgroup').read_text()
    print(json.dumps({'case': 'parent-profile', 'daemon': info['ServerVersion'],
                      'host_pid_matches': True, 'systemd': run(['systemd', '--version']).stdout.splitlines()[0]}), flush=True)
    run([*ctl, 'freeze', 'docker.service'])
    daemon_frozen = True
    assert prop('docker.service', 'FreezerState') == 'frozen'
    before_other = (base / 'other-counter').stat().st_size
    started = time.monotonic()
    run([*ctl, 'freeze', slices[0]])
    assert events(slices[0])['frozen'] == '1'
    stopped_count = (base / 'first-counter').stat().st_size
    run([*ctl, 'kill', '--kill-whom=all', '--signal=SIGKILL', slices[0]])
    wait(lambda: events(slices[0])['populated'] == '0')
    elapsed = time.monotonic() - started
    time.sleep(.2)
    assert (base / 'first-counter').stat().st_size == stopped_count
    assert (base / 'other-counter').stat().st_size > before_other
    assert events(slices[0])['frozen'] == '1'
    print(json.dumps({'case': 'daemon-frozen-brake', 'seconds': elapsed,
                      'other_continues': True, 'killed': True, 'parent_stays_frozen': True}), flush=True)
    run([*ctl, 'thaw', 'docker.service'])
    daemon_frozen = False
    wait(lambda: run([*docker, 'inspect', '--format', '{{.State.Running}}', first]).stdout.strip() == 'false')
    late = launch('late', slices[0], pending=True)
    time.sleep(.75)
    print(json.dumps({'case': 'late-start-observation', 'parent': events(slices[0]),
                      'marker_exists': (base / 'late').exists(), 'cli_status': late.poll()}), flush=True)
    assert events(slices[0])['frozen'] == '1'
    assert not (base / 'late').exists()
    run([*ctl, 'kill', '--kill-whom=all', '--signal=SIGKILL', slices[0]])
    late.communicate(timeout=5)
    assert not (base / 'late').exists()
    print(json.dumps({'case': 'late-start-blocked', 'result': True}), flush=True)
    run([*ctl, 'thaw', slices[0]])
    fresh = launch('fresh', slices[0])
    wait(lambda: (base / 'fresh').exists())
    print(json.dumps({'case': 'explicit-thaw-start', 'result': True}), flush=True)
finally:
    if daemon_frozen:
        run([*ctl, 'thaw', 'docker.service'], check=False)
    for unit in slices:
        run([*ctl, 'thaw', unit], check=False)
    for name in names:
        run([*docker, 'rm', '--force', name], check=False)
    for child in children:
        if child.poll() is None:
            child.terminate()
        child.communicate(timeout=5)
    for unit in slices:
        run([*ctl, 'stop', unit], check=False)
    shutil.rmtree(base)
