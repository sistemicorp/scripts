"""public/git_pull_watcher.sh, in a scratch public folder without SSH keys, so it never pulls."""
import os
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
    env = {**os.environ, "BASH_ENV": fakes.as_posix(), "PUBLIC_DIR": public.as_posix()}

    subprocess.run([WATCHER_SH], env=env, cwd=tmp_path, capture_output=True, timeout=30)

    log = (public / ".git_pull.log").read_text()
    assert ("removed stale running file" in log) == stale
    assert "trigger ignored" not in log
    assert "git pull starting" in log
    assert (public / ".git_pull_result.json").exists()
    assert not (public / ".git_pull_running").exists()
    assert not (public / ".git_trigger").exists()
