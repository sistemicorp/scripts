"""public/prism.sh, with a fake docker that records its command lines.
What it does the same way as lente.sh is in test_lente_sh.py."""
import os
import subprocess
from pathlib import Path

import pytest

PRISM_SH = Path(__file__).resolve().parents[1] / "public" / "prism.sh"
LENTE_IP = "192.168.0.10"


@pytest.fixture
def prism_sh(tmp_path):
    """prism_sh(args...) -> (exit code, arguments of "docker run", None if it was not run)"""
    log = tmp_path / "docker.log"
    docker = tmp_path / "bin" / "docker"
    docker.parent.mkdir()
    docker.write_text(f'#!/bin/bash\n[[ $1 == run ]] && printf "%s\\n" "$@" > {log}\nexit 0\n')
    docker.chmod(0o755)
    env = {**os.environ, "PATH": f"{docker.parent}:{os.environ['PATH']}"}

    def run(*args):
        r = subprocess.run([PRISM_SH, *args], env=env, cwd=tmp_path, capture_output=True,
                           stdin=subprocess.DEVNULL, timeout=30)
        return r.returncode, log.read_text().splitlines() if log.exists() else None

    return run


@pytest.mark.parametrize("restart", ["no", "always"])
def test_start(prism_sh, restart):
    rc, docker = prism_sh(f"--server={LENTE_IP}", f"--restart={restart}", "start")
    assert rc == 0
    assert f"LENTEIP={LENTE_IP}" in docker


@pytest.mark.parametrize("restart", ["no", "always"])
def test_start_without_lente(prism_sh, restart):
    """[Edge] Prism runs stand-alone when LENTEIP is not set"""
    rc, docker = prism_sh("--server=none", f"--restart={restart}", "start")
    assert rc == 0
    assert "" not in docker
    assert not [a for a in docker if a.startswith("LENTEIP")]


def test_enroll_uses_the_name_of_start(prism_sh):
    args = (f"--server={LENTE_IP}", "--hostname=station", "-n", "2")
    _rc, start = prism_sh(*args, "start")
    rc, enroll = prism_sh(*args, "enroll")
    assert rc == 0
    assert enroll[-3:] == ["python", "prism_run.pyc", "--enroll"]
    assert f"LENTEIP={LENTE_IP}" in enroll
    # docker uses the last --hostname
    hostnames = [[a for a in run if a.startswith("--hostname=")][-1] for run in (start, enroll)]
    assert hostnames == ["--hostname=station2"] * 2


@pytest.mark.parametrize("server", [["--server=none"], ["--server=bad"], []])
def test_enroll_needs_a_lente(prism_sh, server):
    """[Unhappy]"""
    assert prism_sh(*server, "enroll") == (1, None)
