"""public/git_pull_watcher.sh, in a scratch public folder.

Without SSH keys it never pulls.  The version check tests use a local folder as the remote.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

WATCHER_SH = Path(__file__).resolve().parents[1] / "public" / "git_pull_watcher.sh"


@pytest.mark.parametrize("stale", [False, True])
def test_trigger_is_handled(tmp_path, stale):
    """[Edge] also when a power cut left the running file of the last pull"""
    public = tmp_path / "public"
    public.mkdir()
    (public / ".git_trigger").touch()
    if stale:
        (public / ".git_pull_running").touch()
    # the watcher sleeps when no trigger is left, which ends it here
    fakes = tmp_path / "fakes.sh"
    fakes.write_text("sleep () { exit 0; }\n")

    env = {**os.environ, "BASH_ENV": str(fakes), "PUBLIC_DIR": str(public)}
    subprocess.run([WATCHER_SH], env=env, cwd=tmp_path, capture_output=True, timeout=10)

    log = (public / ".git_pull.log").read_text()
    assert ("removed stale running file" in log) == stale
    assert "trigger ignored" not in log
    assert "git pull starting" in log
    assert (public / ".git_pull_result.json").exists()
    assert not (public / ".git_pull_running").exists()
    assert not (public / ".git_trigger").exists()


# a sleep in the main loop ends the watcher, one while a fetch runs does not
FAKE_SLEEP = "sleep () { if (( BASH_SUBSHELL )); then command sleep 0.05; else exit 0; fi; }\n"
# the watcher removes the file at its exit
KEEP_AVAILABLE = 'rm () { [[ "$*" == *.git_pull_available.json ]] || command rm "$@"; }\n'


def _git(folder, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-C", folder,
                    *args], check=True, capture_output=True)


def _commit(repo, version):
    (repo / "public").mkdir(exist_ok=True)
    (repo / "public" / "VERSION").write_text(f"branch=master\nversion={version}\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", version)


@pytest.fixture
def repos(tmp_path):
    """A remote, and a clone of it with what the watcher needs as an SSH key"""
    remote, clone = tmp_path / "remote", tmp_path / "clone"
    remote.mkdir()
    _git(remote, "init", "-b", "master")
    _commit(remote, "0.10-1")
    _git(tmp_path, "clone", str(remote), str(clone))
    (clone / "public" / ".ssh").mkdir()
    (clone / "public" / ".ssh" / "id_ed25519").touch()
    return remote, clone


def _watch_once(clone, script=WATCHER_SH, **env):
    fakes_sh = clone.parent / "fakes.sh"
    fakes_sh.write_text(FAKE_SLEEP + KEEP_AVAILABLE)
    public = clone / "public"
    subprocess.run([script], cwd=clone, capture_output=True, timeout=20,
                   env={**os.environ, "BASH_ENV": str(fakes_sh), "PUBLIC_DIR": str(public), **env})
    return json.loads((public / ".git_pull_available.json").read_text())


def test_new_version_is_found_without_a_pull(repos):
    remote, clone = repos
    assert _watch_once(clone)["commits"] == 0

    _commit(remote, "0.10-2")
    found = _watch_once(clone)
    assert (found["success"], found["commits"], found["version"]) == (True, 1, "0.10-2")
    assert "0.10-1" in (clone / "public" / "VERSION").read_text()
    head = subprocess.run(["git", "-C", remote, "rev-parse", "HEAD"], capture_output=True,
                          text=True).stdout.strip()
    assert found["commit"] == head


def test_nothing_is_available_after_a_pull(repos):
    remote, clone = repos
    _commit(remote, "0.10-2")
    (clone / "public" / ".git_trigger").touch()
    assert _watch_once(clone)["commits"] == 0
    assert "0.10-2" in (clone / "public" / "VERSION").read_text()


def test_remote_not_reachable(repos):
    """[Unhappy] refers to test_new_version_is_found_without_a_pull"""
    remote, clone = repos
    remote.rename(remote.with_name("gone"))
    found = _watch_once(clone)
    assert found["success"] is False
    assert found["message"].startswith("fatal:")
    assert "version check failed" in (clone / "public" / ".git_pull.log").read_text()


def test_remote_does_not_answer(repos):
    """[Unhappy] refers to test_new_version_is_found_without_a_pull"""
    __, clone = repos
    bin_dir = clone.parent / "bin"
    bin_dir.mkdir()
    (bin_dir / "git").write_text("#!/bin/sh\nexec sleep 60\n")
    (bin_dir / "git").chmod(0o755)
    found = _watch_once(clone, PATH=f"{bin_dir}:{os.environ['PATH']}", FETCH_TIMEOUT_SECONDS="1")
    assert (found["success"], found["message"]) == (False, "no answer in 1 s")


def test_no_ssh_key(repos):
    """[Unhappy] refers to test_new_version_is_found_without_a_pull"""
    __, clone = repos
    (clone / "public" / ".ssh" / "id_ed25519").unlink()
    found = _watch_once(clone)
    assert (found["success"], found["message"]) == (False, "SSH configuration is invalid")


@pytest.mark.parametrize("new_script, started", [
    ('touch "$PUBLIC_DIR/started"\n', True),
    ('touch "$PUBLIC_DIR/started"\nif\n', False),  # [Unhappy] a syntax error, the old one goes on
])
def test_changed_watcher_starts_again(repos, new_script, started):
    remote, clone = repos
    script = remote / "public" / WATCHER_SH.name
    shutil.copy(WATCHER_SH, script)
    _commit(remote, "0.10-2")
    _git(clone, "pull")
    script.write_text(new_script)
    _commit(remote, "0.10-3")

    public = clone / "public"
    (public / ".git_trigger").touch()
    _watch_once(clone, script=public / WATCHER_SH.name)
    assert (public / "started").exists() == started
    assert ("has an error, not used" in (public / ".git_pull.log").read_text()) != started
