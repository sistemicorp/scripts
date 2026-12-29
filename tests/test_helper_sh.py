"""What public/prism.sh and public/lente.sh have in common, with a fake docker."""
import os
import subprocess
from pathlib import Path

import pytest

PUBLIC = Path(__file__).resolve().parents[1] / "public"
NO_LENTE = {"prism": ["--server=none"], "lente": []}


@pytest.fixture(params=["prism", "lente"])
def name(request):
    return request.param


@pytest.fixture
def helper(tmp_path, name):
    """helper(args..., pull_rc=0) -> (exit code, stderr, docker commands that change something)"""
    log = tmp_path / "docker.log"
    docker = tmp_path / "bin" / "docker"
    docker.parent.mkdir()
    docker.write_text(f'#!/bin/bash\n[[ "$*" == *inspect* || $1 == ps ]] || echo "$*" >> {log}\n'
                      '[[ $1 == pull ]] && exit $PULL_RC\nexit 0\n')
    docker.chmod(0o755)
    (tmp_path / "settings.json").write_text("{}")

    def run(*args, pull_rc=0):
        env = {**os.environ, "PATH": f"{docker.parent}:{os.environ['PATH']}",
               "PULL_RC": str(pull_rc)}
        r = subprocess.run([PUBLIC / f"{name}.sh", *args], env=env, cwd=tmp_path,
                           capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=10)
        return r.returncode, r.stderr, log.read_text().splitlines() if log.exists() else []

    return run


def test_update(helper, name):
    rc, _err, docker = helper(*NO_LENTE[name], "update")
    assert rc == 0
    assert docker[0].startswith("pull ")
    assert f"stop {name}" in docker


def test_update_pull_failed(helper, name):
    """[Unhappy] the running container is not touched"""
    rc, err, docker = helper(*NO_LENTE[name], "update", pull_rc=1)
    assert rc == 1
    assert "The image was not downloaded" in err
    assert len(docker) == 1 and docker[0].startswith("pull ")


@pytest.mark.parametrize("args", [("-i", "repo/image:tag", "update"),
                                  ("update", "-i", "repo/image:tag")])
def test_flags_before_or_after_the_command(helper, args):
    rc, _err, docker = helper(*args)
    assert rc == 0
    assert docker[0] == "pull repo/image:tag"


def test_long_flag_after_the_command(helper):
    rc, _err, docker = helper("update", "--image=repo/image:tag")
    assert rc == 0
    assert docker[0] == "pull repo/image:tag"


@pytest.mark.parametrize("args", [("stop", "start"), ("stop", "--bad"), ("-i", "image"), ("bad",),
                                  ("-n", "2", "stop"), ("-b", "stop")])
def test_bad_command_line(helper, args):
    """[Unhappy] two commands, an unknown flag, no command, an unknown command, removed flags"""
    rc, _err, docker = helper(*args)
    assert rc == 1
    assert docker == []


@pytest.mark.parametrize("flag", ["-r", "-i", "-h", "-s"])
@pytest.mark.parametrize("command", [(), ("stop",)])
def test_short_flag_without_value(helper, name, flag, command):
    """[Unhappy]"""
    if name == "lente" and flag in ("-h", "-s"):
        pytest.skip("prism.sh only")
    rc, err, docker = helper(*command, flag)
    assert rc == 1
    assert f"{flag} requires an argument" in err
    assert docker == []
