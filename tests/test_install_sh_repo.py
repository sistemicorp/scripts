"""install.sh --lente changes from Sistemi's repo to the user's own (scripts#93), with real Git.

Git gets both addresses from folders here, see "computer".  The other commands are the fakes of
test_install_sh_lente.py.
"""
import shutil
import subprocess
from types import SimpleNamespace

import pytest
from test_install_sh_lente import SISTEMI_URL, URL, computer, typed  # noqa: F401

LIVE = {"users.sqlite": "accounts", "stations.sqlite": "stations", ".env": "secrets",
        "sistemi.lic": "license"}
RELEASE = "release"


def git(folder, *args):
    r = subprocess.run(["git", "-C", folder, *args], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def commit(repo, name, text="x\n"):
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    (repo / name).write_text(text)
    git(repo, "add", "-f", name)
    git(repo, "commit", "-q", "-m", name)


@pytest.fixture
def trial(computer, tmp_path, monkeypatch):  # noqa: F811
    """A Lente with Sistemi's scripts that is in use, and the user's repo: a copy made before
    Sistemi's last commit, with a commit on the branch release
    """
    config = tmp_path / "gitconfig"
    sistemi, own = tmp_path / "sistemi", tmp_path / "own"
    config.write_text(f"""[user]
name = t
email = t@example.com
[init]
defaultBranch = master
[url "{sistemi}"]
insteadOf = {SISTEMI_URL}
[url "{own}"]
insteadOf = {URL}
""")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    real_git = shutil.which("git")
    (tmp_path / "bin" / "git").write_text(f'#!/bin/bash\n[[ -n $FAIL && "$*" == *$FAIL* ]] '
                                          f'&& exit 1\nexec {real_git} "$@"\n')

    sistemi.mkdir()
    git(sistemi, "init", "-q")
    shutil.copytree(computer.repo, sistemi / "public")
    (sistemi / ".gitignore").write_text("".join(
        f"public/{name}\n" for name in (*LIVE, "*.pem", ".ssh/", ".lente_options", ".git_pull*")))
    commit(sistemi, "public/VERSION", "version=0.10-1\n")
    git(sistemi, "add", ".")
    git(sistemi, "commit", "-q", "-m", "first")
    git(tmp_path, "clone", "-q", str(sistemi), str(own))
    git(own, "checkout", "-q", "-b", RELEASE)
    commit(own, "public/VERSION", "version=0.10-7\n")
    commit(own, "public/prism/mine.scr")
    git(own, "checkout", "-q", "master")
    commit(sistemi, "public/prism/later.scr")

    r = computer.run(typed=typed(clone=("",)))
    assert r.rc == 0, r.err
    public, clone = computer.public, computer.public.parent
    for name, text in LIVE.items():
        (public / name).write_text(text)

    def change(*answers, **env):
        """ :param answers: from the branch on """
        return computer.run(typed=("y", URL, "y", "y", *answers), DATABASE="0123", **env)

    def state():
        files = {path: path.read_bytes() for path in clone.rglob("*")
                 if path.is_file() and ".git" not in path.relative_to(clone).parts
                 and path.name != ".lente_options"}
        return (files, git(clone, "rev-parse", "HEAD"), git(clone, "branch", "-vv"),
                git(clone, "config", "remote.origin.url"), git(clone, "status", "--porcelain"))

    return SimpleNamespace(change=change, state=state, public=public, clone=clone, own=own,
                           sistemi=sistemi, computer=computer)


def _assert_not_changed(trial, before, r, reason):
    assert r.rc == 1 and reason in r.err, r.out + r.err
    assert "were not changed" in r.err
    assert trial.state() == before
    assert not any(call.startswith("lente.sh") for call in r.calls)
    assert not list(trial.clone.parent.glob("*.settings.json"))
    assert not list(trial.clone.parent.glob("*.sistemi.lic"))


@pytest.mark.parametrize("typed_branch, branch", [(RELEASE, RELEASE), ("", "master")])
def test_change_to_own_repo(trial, typed_branch, branch):
    settings = (trial.public / "settings.json").read_bytes()
    r = trial.change(typed_branch, "y", "n")
    assert r.rc == 0, r.err
    assert git(trial.clone, "rev-parse", "HEAD") == git(trial.own, "rev-parse", branch)
    assert git(trial.clone, "config", "remote.origin.url") == URL
    assert (trial.public / "prism" / "mine.scr").exists() == (branch == RELEASE)
    assert not (trial.public / "prism" / "later.scr").exists()
    assert (trial.public / "settings.json").read_bytes() == settings
    for name, text in LIVE.items():
        assert (trial.public / name).read_text() == text
    assert (trial.public / ".ssh" / "id_ed25519").exists()
    assert not list(trial.clone.parent.glob("*.settings.json"))
    assert "lente.sh start" in r.calls

    # what git_pull_watcher.sh does
    git(trial.own, "checkout", "-q", branch)
    commit(trial.own, "public/prism/new.scr")
    git(trial.clone, "pull")
    assert (trial.public / "prism" / "new.scr").exists()
    # and it is not asked again
    again = trial.computer.run(typed=("y", "n"), DATABASE="0123")
    assert again.rc == 0 and "example scripts" not in again.out


def test_versions_are_shown(trial):
    r = trial.change(RELEASE, "y", "n")
    assert "from version 0.10.1 to 0.10.7, of the branch release" in r.out


@pytest.mark.parametrize("in_own", [False, True])
def test_settings_in_sistemis_repo(trial, in_own):
    """[Edge] a clone from before scripts#92"""
    git(trial.clone, "add", "-f", "public/settings.json")
    git(trial.clone, "commit", "-q", "-m", "as before")
    git(trial.clone, "update-ref", "refs/remotes/origin/master", "HEAD")
    if in_own:
        git(trial.own, "checkout", "-q", RELEASE)
        commit(trial.own, "public/settings.json", "{}")
    settings = (trial.public / "settings.json").read_bytes()
    r = trial.change(RELEASE, "y", "n")
    assert r.rc == 0, r.err
    assert (trial.public / "settings.json").read_bytes() == settings


def test_other_settings_in_own_repo(trial):
    """[Edge] the repo of a client can still have the file"""
    git(trial.own, "checkout", "-q", RELEASE)
    commit(trial.own, "public/settings.json", "{}")
    settings = (trial.public / "settings.json").read_bytes()
    assert trial.change(RELEASE, "y", "n").rc == 0
    assert (trial.public / "settings.json").read_bytes() == settings


def test_new_files_stay(trial):
    """[Edge] scripts of Your First Test, that are not in a repo"""
    script = trial.public / "prism" / "mycompany" / "P001.scr"
    script.parent.mkdir()
    script.write_text("mine")
    r = trial.change(RELEASE, "y", "n")
    assert r.rc == 0, r.err
    assert "public/prism/mycompany/" in r.out
    assert script.read_text() == "mine"


def test_own_commits_that_are_pushed(trial):
    """[Edge] work that started in the trial"""
    commit(trial.clone, "public/prism/work.scr")
    git(trial.clone, "push", "-q", str(trial.own), "HEAD:refs/heads/work")
    r = trial.change("work", "y", "n")
    assert r.rc == 0, r.err
    assert (trial.public / "prism" / "work.scr").exists()


def test_key_not_added(trial):
    """[Unhappy] the key is kept for the next time"""
    before = trial.state()
    r = trial.computer.run(typed=("y", URL, "y", "y", "n"), FAIL="ls-remote")
    assert r.rc == 1 and "when the key is added" in r.err
    assert trial.state() == before


def test_local_changes(trial):
    """[Unhappy]"""
    (trial.public / "prism" / "api.py").write_text("changed")
    before = trial.state()
    _assert_not_changed(trial, before, trial.change(RELEASE, "y", "n"), "prism/api.py")


@pytest.mark.parametrize("branch", ["master", "test"])
def test_commits_that_are_not_pushed(trial, branch):
    """[Unhappy] also on another branch than the one of Lente"""
    git(trial.own, "branch", "test")
    git(trial.clone, "checkout", "-q", "-B", branch, "--track", "origin/master")
    commit(trial.clone, "public/prism/work.scr")
    git(trial.clone, "checkout", "-q", "master")
    before = trial.state()
    _assert_not_changed(trial, before, trial.change(branch, "y", "n"), "work.scr")


def test_another_history(trial):
    """[Unhappy] the files were copied to a new repo"""
    shutil.rmtree(trial.own / ".git")
    git(trial.own, "init", "-q")
    git(trial.own, "add", ".")
    git(trial.own, "commit", "-q", "-m", "copied")
    before = trial.state()
    _assert_not_changed(trial, before, trial.change("", "y", "n"), "another history")


def test_no_scripts_in_the_branch(trial):
    """[Unhappy]"""
    git(trial.own, "checkout", "-q", RELEASE)
    git(trial.own, "rm", "-q", "public/lente.sh")
    git(trial.own, "commit", "-q", "-m", "removed")
    before = trial.state()
    _assert_not_changed(trial, before, trial.change(RELEASE, "y", "n"), "has no public/lente.sh")


@pytest.mark.parametrize("name", [name for name in LIVE if name != "sistemi.lic"])
def test_live_file_in_own_repo(trial, name):
    """[Unhappy] git would replace it without a question, as it is in .gitignore"""
    git(trial.own, "checkout", "-q", RELEASE)
    commit(trial.own, f"public/{name}", "other")
    before = trial.state()
    _assert_not_changed(trial, before, trial.change(RELEASE, "y", "n"), f"public/{name}")


@pytest.fixture
def own_license(trial):
    """The user's repo has a license, and Lente has one too"""
    git(trial.own, "checkout", "-q", RELEASE)
    commit(trial.own, "public/sistemi.lic", "own license")
    return trial.public / "sistemi.lic"


def test_license_in_own_repo(trial, own_license):
    """It replaces the one of Lente, the other files stay"""
    r = trial.change(RELEASE, "y", "n")
    assert r.rc == 0, r.err
    assert "license of your repo replaces" in r.out
    assert own_license.read_text() == "own license"
    assert (trial.public / "users.sqlite").read_text() == LIVE["users.sqlite"]
    assert git(trial.clone, "status", "--porcelain", "--untracked-files=no") == ""
    assert not list(trial.clone.parent.glob("*.sistemi.lic"))


def test_license_in_own_repo_not_confirmed(trial, own_license):
    """[Unhappy]"""
    before = trial.state()
    _assert_not_changed(trial, before, trial.change(RELEASE, "n"), "Stopped")


@pytest.mark.parametrize("new_is_there", [False, True])
def test_license_power_cut(trial, new_is_there):
    """[Unhappy] while the license is set aside, the next run puts it back if there is no other"""
    live, kept = trial.public / "sistemi.lic", trial.clone.parent / "scripts.sistemi.lic"
    live.rename(kept)
    if new_is_there:
        live.write_text("own license")
    r = trial.computer.run(typed=("y", "", "n"), DATABASE="0123")
    assert r.rc == 0, r.err
    assert live.read_text() == ("own license" if new_is_there else LIVE["sistemi.lic"])
    assert not kept.exists()


def test_git_pull_is_running(trial):
    """[Unhappy]"""
    (trial.public / ".git_pull_running").touch()
    before = trial.state()
    _assert_not_changed(trial, before, trial.change(RELEASE, "y", "n"), "git pull is running")


def test_not_confirmed(trial):
    """[Unhappy]"""
    before = trial.state()
    _assert_not_changed(trial, before, trial.change(RELEASE, "n"), "Stopped")


@pytest.mark.parametrize("step", ["checkout -q --no-overwrite-ignore --no-track -B release",
                                  "remote add origin git@", "--set-upstream-to=origin/release"])
def test_git_fails(trial, step):
    """[Unhappy] for example a full disk, it goes back"""
    before = trial.state()
    _assert_not_changed(trial, before, trial.change(RELEASE, "y", FAIL=step), "Git could not")


@pytest.mark.parametrize("step", ["checkout -q --no-overwrite-ignore --no-track -B release",
                                  "--set-upstream-to=origin/release"])
def test_git_fails_license_in_own_repo(trial, own_license, step):
    """[Unhappy] the license of Lente is put back too"""
    before = trial.state()
    _assert_not_changed(trial, before, trial.change(RELEASE, "y", FAIL=step), "Git could not")


def test_power_cut(trial):
    """[Unhappy] while the settings are set aside, the next run puts them back"""
    settings = trial.public / "settings.json"
    before = settings.read_bytes()
    settings.rename(trial.clone.parent / "scripts.settings.json")
    r = trial.computer.run(typed=("y", "", "n"), DATABASE="0123")
    assert r.rc == 0, r.err
    assert settings.read_bytes() == before
