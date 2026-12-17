"""Tests for hooks/pre-commit, run in a scratch git repo.

Run from the scripts repo root: python -m pytest tests
Skipped when git or bash is not installed.
"""
import os
import shutil
import subprocess

import pytest

HOOK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "hooks", "pre-commit")

pytestmark = pytest.mark.skipif(not (shutil.which("git") and shutil.which("bash")),
                                reason="needs git and bash")

GIT_ENV = {"GIT_AUTHOR_NAME": "test", "GIT_AUTHOR_EMAIL": "test@example.com",
           "GIT_COMMITTER_NAME": "test", "GIT_COMMITTER_EMAIL": "test@example.com",
           "GIT_CONFIG_NOSYSTEM": "1", "HOME": "."}


def git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True,
                   env={**os.environ, **GIT_ENV})


def run_hook(repo):
    return subprocess.run(["bash", HOOK], cwd=repo, capture_output=True, text=True,
                          env={**os.environ, **GIT_ENV})


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    (tmp_path / "public").mkdir()
    (tmp_path / "a.txt").write_text("a")
    return tmp_path


def test_no_tag_message(repo):
    # [Unhappy] no reachable tag: refused with a message that says why
    git(repo, "add", "a.txt")
    git(repo, "commit", "-q", "-m", "first")
    p = run_hook(repo)
    assert p.returncode != 0
    assert "no release tag found" in p.stderr
    assert not (repo / "public" / "VERSION").exists()


def test_no_commit_yet_message(repo):
    # [Unhappy] before the first commit there is no tag either
    p = run_hook(repo)
    assert p.returncode != 0
    assert "no release tag found" in p.stderr


def test_version_from_tag(repo):
    git(repo, "add", "a.txt")
    git(repo, "commit", "-q", "-m", "first")
    git(repo, "tag", "0.1")
    p = run_hook(repo)
    assert p.returncode == 0, p.stderr
    assert "version=0.1-1" in (repo / "public" / "VERSION").read_text()
