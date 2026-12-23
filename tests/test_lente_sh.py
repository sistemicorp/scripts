"""public/lente.sh, with a fake docker that records its command lines, and what prism.sh
does the same way.  Also udev-install-usbusers.sh."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
UDEV_SH = REPO / "udev-install-usbusers.sh"
START_FLAGS = {"lente": [], "prism": ["--server=192.168.0.10"]}
SHORT_FLAGS = [("lente", f) for f in ("-r", "-n", "-i")] + \
              [("prism", f) for f in ("-r", "-h", "-s", "-n", "-i")]
DOCKER_FAILED = 125


@pytest.fixture
def helper(tmp_path):
    """helper(name, args..., fail=docker command that fails)
    -> (exit code, stderr, [arguments of each docker call])"""
    log = tmp_path / "docker.log"
    cwd = tmp_path / "with space"  # the public folder may have one in its path
    cwd.mkdir()
    docker = tmp_path / "bin" / "docker"
    docker.parent.mkdir()
    # one line per call, | between the arguments
    docker.write_text(f'#!/bin/bash\n(IFS="|"; echo "$*") >> {log}\n'
                      f'[[ $1 != "$FAIL" ]] || exit {DOCKER_FAILED}\n')
    docker.chmod(0o755)

    def run(name, *args, fail=""):
        env = {**os.environ, "PATH": f"{docker.parent}:{os.environ['PATH']}", "FAIL": fail}
        log.write_text("")
        r = subprocess.run([REPO / "public" / f"{name}.sh", *args], cwd=cwd, env=env, text=True,
                           capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        return r.returncode, r.stderr, [c.split("|") for c in log.read_text().splitlines()]

    return run


both = pytest.mark.parametrize("name", ["lente", "prism"])


@both
@pytest.mark.parametrize("restart", ["no", "always"])
def test_start(helper, name, restart):
    rc, _err, calls = helper(name, *START_FLAGS[name], "-r", restart, "start")
    assert rc == 0
    run = calls[-1]
    assert run[0] == "run"
    assert ("--restart=always" in run) == (restart == "always")
    assert ("--rm" in run) == (restart == "no")
    # a path with a space stays one argument
    assert run[run.index("-v") + 1].endswith("/with space:/app/public")


@both
@pytest.mark.parametrize("flags", [["-i", "repo/img:1"],
                                   ["--image=repo/img:1", "--restart=always"]])
def test_flags_reach_docker(helper, name, flags):
    rc, _err, calls = helper(name, *START_FLAGS[name], "-n", "2", "-b", *flags, "start")
    assert rc == 0
    assert calls[:2] == [["stop", f"{name}2"], ["rm", f"{name}2"]]
    run = calls[-1]
    assert run[run.index("--name") + 1] == f"{name}2"
    assert "--network=bridge" in run
    assert ("--restart=always" in run) == ("--restart=always" in flags)
    assert run[-1] == "repo/img:1"


@both
def test_start_fails_when_docker_run_fails(helper, name):
    """[Unhappy] a caller sees that nothing runs"""
    rc, _err, calls = helper(name, *START_FLAGS[name], "start", fail="run")
    assert calls[-1][0] == "run"
    assert rc == DOCKER_FAILED


@both
def test_update(helper, name):
    rc, _err, calls = helper(name, "-n", "2", "-i", "repo/img:1", "update")
    assert rc == 0
    assert calls[0] == ["pull", "repo/img:1"]
    assert sorted(c[0] for c in calls[1:]) == ["container", "stop", "update"]
    assert all(c[-1] == f"{name}2" for c in calls[1:])


@both
def test_update_keeps_the_container_when_pull_fails(helper, name):
    """[Unhappy] no internet, or a wrong tag"""
    rc, err, calls = helper(name, "update", fail="pull")
    assert rc == 1
    assert "docker pull failed" in err
    assert [c[0] for c in calls] == ["pull"]


@both
def test_flags_after_the_command(helper, name):
    """[Edge] not ignored, or stop would act on the wrong container"""
    rc, _err, calls = helper(name, "stop", "-n", "2")
    assert rc == 0
    assert calls and all(c[-1] == f"{name}2" for c in calls)


@both
@pytest.mark.parametrize("args", [["start", "stop"], ["stop", "2"], ["bad"], ["-b"]])
def test_needs_one_known_command(helper, name, args):
    """[Unhappy]"""
    rc, _err, calls = helper(name, *START_FLAGS[name], *args)
    assert (rc, calls) == (1, [])


@pytest.mark.parametrize("name, flag", SHORT_FLAGS)
def test_short_flag_without_its_value(helper, name, flag):
    """[Unhappy] a message, it used to loop forever"""
    rc, err, calls = helper(name, flag)
    assert (rc, calls) == (1, [])
    assert f"{flag} requires an argument" in err


# --- udev-install-usbusers.sh

@pytest.fixture
def udev(tmp_path):
    """udev(root, fail=command that fails) -> (exit code, output, command lines)
    Nothing is installed, the commands are fakes."""
    log = tmp_path / "log"
    log.touch()
    # bash reads this file before the script
    fakes = tmp_path / "fakes.sh"
    fakes.write_text("".join(
        f'{name} () {{ echo "{name} $*" >> "{log.as_posix()}"; [[ $FAIL != {name} ]]; }}\n'
        for name in ("groupadd", "usermod", "tee", "udevadm")))

    def run(root, fail=""):
        text = UDEV_SH.read_text()
        assert "$EUID" in text  # bash does not let a test set it
        script = tmp_path / UDEV_SH.name
        script.write_text(text.replace("$EUID", "0" if root else "1000"))
        script.chmod(0o755)
        env = {**os.environ, "BASH_ENV": fakes.as_posix(), "FAIL": fail, "SUDO_USER": "someone"}
        r = subprocess.run([script], env=env, capture_output=True, text=True, timeout=30)
        return r.returncode, r.stdout + r.stderr, log.read_text().splitlines()

    return run


RULE = "tee /etc/udev/rules.d/99-usbusers.rules"


def test_udev_adds_the_user_who_ran_sudo(udev):
    rc, out, calls = udev(root=True)
    assert rc == 0
    assert calls == ["groupadd -f usbusers",  # -f, or a second run fails
                     "usermod -a -G usbusers someone", RULE,
                     "udevadm control --reload", "udevadm trigger"]
    assert "has been installed" in out


def test_udev_needs_root(udev):
    """[Unhappy]"""
    rc, out, calls = udev(root=False)
    assert (rc, calls) == (1, [])
    assert "sudo" in out


@pytest.mark.parametrize("fail", ["groupadd", "tee"])
def test_udev_does_not_say_installed_when_it_failed(udev, fail):
    """[Unhappy]"""
    rc, out, _calls = udev(root=True, fail=fail)
    assert rc != 0
    assert "has been installed" not in out


@pytest.mark.parametrize("fail", ["usermod", "udevadm"])
def test_udev_installs_the_rule_anyway(udev, fail):
    """[Edge] a user who is not in /etc/passwd; udev that needs a reboot"""
    rc, out, calls = udev(root=True, fail=fail)
    assert rc == 0
    assert RULE in calls
    assert "has been installed" in out


@pytest.mark.skipif(not (shutil.which("git") and (REPO / ".git").exists()),
                    reason="needs a git clone")
def test_scripts_are_executable_in_git():
    """The docs run them with ./, and a change made on Windows can lose the bit"""
    out = subprocess.run(["git", "ls-files", "-s", "*.sh"], cwd=REPO, check=True,
                         capture_output=True, text=True).stdout
    assert out
    assert [line for line in out.splitlines() if not line.startswith("100755")] == []
