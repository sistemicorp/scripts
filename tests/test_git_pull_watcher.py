"""public/git_pull_watcher.sh, in a scratch public folder, and pulls from a scratch repo."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

WATCHER_SH = Path(__file__).resolve().parents[1] / "public" / "git_pull_watcher.sh"

GIT_ENV = {"GIT_AUTHOR_NAME": "test", "GIT_AUTHOR_EMAIL": "test@example.com",
           "GIT_COMMITTER_NAME": "test", "GIT_COMMITTER_EMAIL": "test@example.com",
           "GIT_CONFIG_NOSYSTEM": "1", "HOME": "."}


def run_watcher(tmp_path, public):
    # the watcher sleeps when no trigger is left, which ends it here
    fakes = tmp_path / "fakes.sh"
    fakes.write_text("sleep () { exit 0; }\n")
    env = {**os.environ, **GIT_ENV, "BASH_ENV": fakes.as_posix(),
           "PUBLIC_DIR": public.as_posix()}
    subprocess.run([WATCHER_SH], env=env, cwd=tmp_path, capture_output=True, timeout=30)


@pytest.mark.parametrize("stale", [False, True])
def test_trigger_is_handled(tmp_path, stale):
    """[Edge] also when a power cut left the running file of the last pull"""
    public = tmp_path / "public"  # without SSH keys, so it does not pull
    public.mkdir()
    (public / ".git_trigger").touch()
    if stale:
        (public / ".git_pull_running").touch()

    run_watcher(tmp_path, public)

    log = (public / ".git_pull.log").read_text()
    assert ("removed stale running file" in log) == stale
    assert "trigger ignored" not in log
    assert "git pull starting" in log
    assert (public / ".git_pull_result.json").exists()
    assert not (public / ".git_pull_running").exists()
    assert not (public / ".git_trigger").exists()


def git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True,
                   env={**os.environ, **GIT_ENV})


def commit(repo, **files):
    for name, text in files.items():
        (repo / name).write_text(text)
    git(repo, "add", *files)
    git(repo, "commit", "-q", "-m", "change")


@pytest.mark.skipif(not shutil.which("git"), reason="needs git")
@pytest.mark.parametrize("upstream_files, local_files, success, message", [
    ({}, {}, True, "git pull: Already up to date."),
    # git prints "create mode 100644 new" after the line with the number of files
    ({"old": "2", "new": "1"}, {}, True, "git pull: 2 files changed, "),
    # [Unhappy]
    ({"old": "2"}, {"old": "3"}, False,
     "git pull failed with exit code 1: CONFLICT (content): Merge conflict in old"),
], ids=["up to date", "new file", "conflict"])
def test_result_message(tmp_path, upstream_files, local_files, success, message):
    """Lente shows it to the admin who pressed git pull"""
    upstream, clone = tmp_path / "upstream", tmp_path / "clone"
    upstream.mkdir()
    git(upstream, "init", "-q")
    commit(upstream, old="1")
    git(tmp_path, "clone", "-q", "upstream", "clone")
    git(clone, "config", "pull.rebase", "false")
    if upstream_files:
        commit(upstream, **upstream_files)
    if local_files:
        commit(clone, **local_files)
    public = clone / "public"
    (public / ".ssh").mkdir(parents=True)
    (public / ".ssh" / "id_ed25519").touch()
    (public / ".git_trigger").touch()

    run_watcher(tmp_path, public)

    result = json.loads((public / ".git_pull_result.json").read_text())
    assert result["success"] is success
    assert result["message"].startswith(message)
