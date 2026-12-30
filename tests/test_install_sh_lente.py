"""install.sh --lente installs the root Lente (sistemicorp/a09-lente#132).

As in test_install_sh.py, all commands that change the computer only write what they are asked to do
to calls.log.  "git clone" makes a small scripts repo, without a settings.json.
"""
import json
import os
import shutil
import stat
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_install_sh import FAKES, INSTALL_SH, NAME

PUBLIC = INSTALL_SH.parent
URL = "git@git.example.com:me/scripts.git"
EMAIL, PASSWORD = "me@example.com", "a-long-password"
# as it was in git before scripts#92, a repo of a client can still have it
EXAMPLE_SETTINGS = """{
  // the example of the scripts repo
  "demo": true,
  "site_key": "demo-site-key-change-me",
  "max_runners": 1,
}"""
LENTE_SH = """#!/bin/bash
echo "lente.sh $*" >> "$CALLS"
echo "$HOSTNAME" > "$SECRETS/hostname"
echo "restart=always" > .lente_options
"""
LENTE_FAKES = {
    **FAKES,
    # the arguments, and apart from them the secrets that it gets in another way
    "docker": """
[[ $1 == version ]] && exit 0
[[ $1 == ps && $* == *lente_postgres* ]] && { echo "$DATABASE"; exit 0; }
[[ $1 == ps || $1 == logs ]] && exit 0
[[ "$1 $2" == "image inspect" ]] && { [[ -n $HAS_IMAGES ]]; exit; }
echo "docker $*" >> "$CALLS"
[[ "$1 $2" == "pull sistemicorp/lente" && -n $NO_DOCKER_HUB ]] && exit 1
[[ $* == *POSTGRES_PASSWORD* ]] && echo "$POSTGRES_PASSWORD" > "$SECRETS/database"
[[ $* == *add_admin* ]] && cat > "$SECRETS/admin"
exit 0""",
    "git": """[[ $1 == -C ]] && { echo "$ORIGIN"; exit; }
echo "git $*" >> "$CALLS"
echo "$GIT_SSH_COMMAND" > "$SECRETS/ssh_command"
[[ -n $NO_ACCESS ]] && exit 128
[[ $1 == ls-remote ]] && { printf "$REFS"; exit; }
mkdir -p "${!#}/.git" && cp -r "$REPO" "${!#}/public" """,
    "ip": 'printf "$ADDRESSES"',
    "ssh-keyscan": """echo "$*" > "$SECRETS/scan"
[[ -z $NO_INTERNET ]] && echo "host ssh-ed25519 AAAA" """,
    "ssh-keygen": """if [[ $1 == -l ]]; then echo "256 SHA256:abc host (ED25519)"; exit; fi
echo private > "${!#}"; echo "ssh-ed25519 PUBLIC" > "${!#}.pub" """,
}
PULL_LENTE = "docker pull sistemicorp/lente"
ACCOUNT = ("y", EMAIL, PASSWORD, PASSWORD)
# the address, the fingerprints are right, the key is added, Enter for the main branch
CLONE = (URL, "y", "y", "")
SISTEMI_URL = "https://github.com/sistemicorp/scripts.git"
REFS = r"ref: refs/heads/main\tHEAD\n1\tHEAD\n1\trefs/heads/main\n2\trefs/heads/release\n"
RESTART, HTTPS, NO_HTTPS = "y", "y", "n"
ADDRESSES = r"""2: eth0    inet 192.168.0.10/24 brd 192.168.0.255 scope global eth0\\ valid_lft 9sec
3: docker0    inet 172.17.0.1/16 brd 172.17.255.255 scope global docker0\\ valid_lft 9sec
4: br-1a2b    inet 172.18.0.1/16 brd 172.18.255.255 scope global br-1a2b\\ valid_lft 9sec
5: wg0    inet 10.99.0.1/24 scope global wg0\\ valid_lft 9sec
"""


def typed(clone=CLONE, https=HTTPS, account=ACCOUNT):
    return ("y", NAME, *clone, https, *account, RESTART)


@pytest.fixture
def computer(tmp_path):
    """A new computer: run(*args, typed=...), and the state it leaves"""
    bin_dir, calls = tmp_path / "bin", tmp_path / "calls.log"
    secrets, name_file, repo = tmp_path / "secrets", tmp_path / "name", tmp_path / "repo"
    for folder in (bin_dir, secrets, repo / "prism"):
        folder.mkdir(parents=True)
    for name, text in LENTE_FAKES.items():
        (bin_dir / name).write_text(f"#!/bin/bash\n{text}\n")
        (bin_dir / name).chmod(0o755)
    (repo / "prism" / "api.py").touch()
    (repo / "lente.sh").write_text(LENTE_SH)
    (repo / "lente.sh").chmod(0o755)
    for name in ("git_pull_watcher.sh", "openssl_req.cnf"):
        shutil.copy(PUBLIC / name, repo)
    name_file.write_text("ubuntu\n")
    (tmp_path / "os-release").write_text("ID=ubuntu\n")
    (tmp_path / "hosts").write_text("127.0.0.1 localhost\n")
    install_sh = tmp_path / "install.sh"
    install_sh.write_text(INSTALL_SH.read_text().replace("PAGE_TIMEOUT_S=180", "PAGE_TIMEOUT_S=0")
                          .replace("rsa:4096", "rsa:2048")  # faster
                          .replace("=/etc/os", f"={tmp_path}/os")
                          .replace("=/etc/hosts", f"={tmp_path}/hosts"))
    home = tmp_path / "home"
    public = home / "git" / "scripts" / "public"

    def run(*args, typed=typed(), **env):
        calls.write_text("")
        env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "CALLS": str(calls),
               "HOME": str(home), "NAME_FILE": str(name_file), "SECRETS": str(secrets),
               "REPO": str(repo), "ORIGIN": URL, "REFS": REFS, "ADDRESSES": "",
               **env}
        r = subprocess.run(["bash", install_sh, *(args or ("--lente",))], env=env, cwd=tmp_path,
                           input="".join(f"{line}\n" for line in typed), capture_output=True,
                           text=True, timeout=60)
        return SimpleNamespace(rc=r.returncode, out=r.stdout, err=r.stderr,
                               calls=calls.read_text().splitlines())

    return SimpleNamespace(run=run, public=public, home=home, repo=repo,
                           secret=lambda name: (secrets / name).read_text().rstrip("\n"),
                           settings=lambda: json.loads((public / "settings.json").read_text()))


def _mode(path: Path):
    return stat.S_IMODE(path.stat().st_mode)


def test_root_lente(computer):
    r = computer.run()
    assert r.rc == 0, r.err
    done = [" ".join(call.split()[:2]) for call in r.calls]
    assert done == ["sudo hostnamectl", "git ls-remote", "git clone", "docker pull", "docker pull",
                    "docker run", "docker run", "lente.sh --restart=always",
                    "curl https://127.0.0.1:6595/ready", "sudo install", "sudo systemctl",
                    "sudo systemctl", "sudo systemctl"]

    settings = computer.settings()
    assert (settings["root_authority"], settings["use_https"]) == (True, True)
    assert len(settings["site_key"]) >= 32
    # the others are made on the Settings page, Lente does not use them here
    assert settings.keys() == {"site_key", "use_https", "root_authority", "result_server_url",
                               "postgres"}
    assert _mode(computer.public / "settings.json") == 0o600
    assert _mode(computer.public / "key.pem") == 0o600
    assert (computer.public / "cert.pem").exists()


def test_new_name_is_used(computer):
    """[Edge] the session has the old name in its environment"""
    assert computer.run(HOSTNAME="ubuntu").rc == 0
    assert computer.secret("hostname") == NAME


def test_secrets_are_not_shown(computer):
    """Not on the screen, and not in the arguments of a command, which all users can see"""
    r = computer.run()
    settings = computer.settings()
    password = settings["postgres"]["resultbasekeysv1"]["pw"]
    assert computer.secret("database") == password
    assert computer.secret("admin") == PASSWORD
    for secret in (password, settings["site_key"], PASSWORD):
        assert secret not in r.out + r.err + "".join(r.calls)


def test_key_of_the_repo(computer):
    """git_pull_watcher.sh finds the key that was used for the clone"""
    r = computer.run()
    assert "ssh-ed25519 PUBLIC" in r.out
    assert "StrictHostKeyChecking=yes" in computer.secret("ssh_command")
    ssh = computer.public / ".ssh"
    assert {path.name for path in ssh.iterdir()} == {"id_ed25519", "id_ed25519.pub", "known_hosts"}
    assert _mode(ssh) == 0o700
    assert not (computer.home / "git" / "scripts.ssh").exists()


@pytest.mark.parametrize("url, scan", [
    (URL, "-p 22 git.example.com"),
    ("ssh://git@git.example.com:2222/me/scripts.git", "-p 2222 git.example.com")])
def test_git_service(computer, url, scan):
    """[Edge] another service than GitHub, also on another port"""
    assert computer.run(typed=typed(clone=("https://x/y.git", url, "y", "y", ""))).rc == 0
    assert computer.secret("scan") == scan


def test_without_https(computer):
    r = computer.run(typed=typed(https=NO_HTTPS))
    assert r.rc == 0, r.err
    assert computer.settings()["use_https"] is False
    assert not (computer.public / "cert.pem").exists()
    assert "curl http://127.0.0.1:6595/ready" in r.calls


def test_example_settings_in_the_repo(computer):
    """[Edge] the repo of a client can still have the example"""
    (computer.repo / "settings.json").write_text(EXAMPLE_SETTINGS)
    r = computer.run()
    assert r.rc == 0, r.err
    settings = computer.settings()
    assert settings["root_authority"] is True and "demo" not in settings
    assert len(settings["site_key"]) >= 32
    assert settings["max_runners"] == 1  # not changed
    assert _mode(computer.public / "settings.json") == 0o600


@pytest.mark.parametrize("left", [None, EXAMPLE_SETTINGS])
def test_settings_were_lost(computer, left):
    """[Unhappy] a new site_key is only made if the user wants it, the stations don't have it"""
    computer.run()
    old_key = computer.settings()["site_key"]
    path = computer.public / "settings.json"
    path.unlink()
    if left:
        path.write_text(left)
    r = computer.run(typed=("y", ""), DATABASE="0123", HAS_IMAGES="1")
    assert r.rc == 1
    assert "from your backup" in r.out and "it was not made" in r.err
    assert (path.read_text() if path.exists() else None) == left
    assert not any(call.startswith("lente.sh") for call in r.calls)

    r = computer.run(typed=("y", "y", NO_HTTPS, "n"), DATABASE="0123", HAS_IMAGES="1")
    assert r.rc == 0, r.err
    assert computer.settings()["site_key"] not in (old_key, "demo-site-key-change-me")


def test_old_image_is_here(computer):
    """[Edge] the first installation gets the released image, a later one keeps what it has"""
    assert PULL_LENTE in computer.run(HAS_IMAGES="1").calls
    r = computer.run(typed=("y", "n"), DATABASE="0123", HAS_IMAGES="1")
    assert r.rc == 0, r.err
    assert PULL_LENTE not in r.calls


def test_old_image_and_no_docker_hub(computer):
    """[Unhappy] refers to test_old_image_is_here, the old image is not started"""
    r = computer.run(HAS_IMAGES="1", NO_DOCKER_HUB="1")
    assert r.rc == 1 and "sistemicorp/lente could not be downloaded" in r.err
    assert not any(call.startswith("lente.sh") for call in r.calls)


@pytest.mark.parametrize("url, shown", [("git@github.com:me/scripts.git", True), (URL, False)])
def test_fingerprints_of_github(computer, url, shown):
    """The page to compare them with is only known for GitHub"""
    r = computer.run(typed=typed(clone=(url, "y", "y", "")))
    assert ("https://docs.github.com/" in r.out) == shown


@pytest.mark.parametrize("https, scheme", [(HTTPS, "https"), (NO_HTTPS, "http")])
def test_addresses_for_other_computers(computer, https, scheme):
    """The LAN and the VPN, not those of Docker"""
    r = computer.run(typed=typed(https=https), ADDRESSES=ADDRESSES)
    assert r.rc == 0, r.err
    shown = [line.strip() for line in r.out.splitlines() if line.endswith(":6595")]
    assert shown == [f"It runs at {scheme}://127.0.0.1:6595", f"{scheme}://192.168.0.10:6595",
                     f"{scheme}://10.99.0.1:6595"]


def test_no_network(computer):
    """[Edge] only the address on this computer"""
    r = computer.run()
    assert r.rc == 0, r.err
    assert "It runs at https://127.0.0.1:6595" in r.out
    assert "From another computer" not in r.out


def test_run_again(computer):
    """[Edge] keeps the clone, the settings, the certificate, the database and the accounts"""
    computer.run()
    kept = [computer.public / name for name in ("settings.json", "cert.pem", "key.pem")]
    before = [path.read_bytes() for path in kept]
    r = computer.run(typed=("y", "n"), DATABASE="0123")
    assert r.rc == 0, r.err
    assert [path.read_bytes() for path in kept] == before
    assert "docker start lente_postgres" in r.calls
    assert not any(call.startswith(("git", "docker run", "sudo hostnamectl")) for call in r.calls)
    assert "lente.sh start" in r.calls


def test_clone_failed(computer):
    """[Unhappy] the key was not added.  Running it again uses the same key"""
    r = computer.run(typed=typed(clone=(*CLONE[:-1], "n"))[:-6], NO_ACCESS="1")
    assert r.rc == 1 and "run this script again when the key is added" in r.err
    key = computer.home / "git" / "scripts.ssh" / "id_ed25519"
    key.write_text("the same key")
    assert computer.run().rc == 0
    assert (computer.public / ".ssh" / "id_ed25519").read_text() == "the same key"


@pytest.mark.parametrize("answers, branch", [
    (("",), "main"),
    (("release",), "release"),
    (("releas", "main HEAD", "release"), "release"),  # [Unhappy] asks again
])
def test_branch(computer, answers, branch):
    """The branch that Lente uses, the main branch of the repo is the default (scripts#93)"""
    r = computer.run(typed=typed(clone=(*CLONE[:-1], *answers)))
    assert r.rc == 0, r.err
    clone = next(call for call in r.calls if call.startswith("git clone"))
    assert clone.startswith(f"git clone --branch {branch} {URL} ")
    assert r.out.count("The repo has no branch") == len(answers) - 1


def test_empty_repo(computer):
    """[Unhappy]"""
    r = computer.run(typed=typed(clone=CLONE[:-1]), REFS="")
    assert r.rc == 1 and "is empty" in r.err


@pytest.mark.parametrize("answer", ["", SISTEMI_URL, "git@github.com:sistemicorp/scripts.git"])
def test_sistemis_scripts(computer, answer):
    """Try It: Sistemi's public repo, without a key (scripts#93)"""
    r = computer.run(typed=typed(clone=(answer,)), ORIGIN=SISTEMI_URL)
    assert r.rc == 0, r.err
    git = [call for call in r.calls if call.startswith("git")]
    assert git == [f"git clone {SISTEMI_URL} {computer.home}/git/scripts"]
    assert not (computer.public / ".ssh").exists()
    assert "follow the 'Setup' panel" in r.out


def test_sistemis_scripts_not_reachable(computer):
    """[Unhappy]"""
    r = computer.run(typed=typed(clone=("",)), NO_ACCESS="1")
    assert r.rc == 1 and "it needs internet access" in r.err


@pytest.mark.parametrize("url, asked", [
    (SISTEMI_URL, True), (SISTEMI_URL.removesuffix(".git"), True),
    ("git@github.com:SistemiCorp/scripts.git", True),
    ("git@github.com:me/scripts.git", False), ("https://github.com/sistemicorp/scripts2", False)])
def test_run_again_with_sistemis_scripts(computer, url, asked):
    """[Edge] it offers to change the repo, Enter keeps it"""
    computer.run(typed=typed(clone=("",)))
    r = computer.run(typed=("y", *([""] if asked else []), "n"), DATABASE="0123", ORIGIN=url)
    assert r.rc == 0, r.err
    assert ("uses Sistemi's example scripts" in r.out) == asked
    assert not any(call.startswith("git") for call in r.calls)


def test_fingerprints_are_wrong(computer):
    """[Unhappy] somebody on the network answers instead of the Git service"""
    r = computer.run(typed=typed(clone=(URL, "n")))
    assert r.rc == 1 and "nothing was sent" in r.err
    assert not any(call.startswith("git") for call in r.calls)


def test_git_service_not_reachable(computer):
    """[Unhappy]"""
    r = computer.run(NO_INTERNET="1")
    assert r.rc == 1 and "git.example.com can't be reached" in r.err


def test_another_repo(computer):
    """[Unhappy] it is not a copy of the scripts repo"""
    (computer.repo / "prism" / "api.py").unlink()
    r = computer.run()
    assert r.rc == 1 and "must be a copy of Sistemi's scripts repo" in r.err
    assert not any(call.startswith("docker") for call in r.calls)


def test_existing_database(computer):
    """[Edge] Lente is installed again, the database of before is kept"""
    (computer.home / "lente_postgres_data" / "datadir").mkdir(parents=True)
    r = computer.run(typed=("y", NAME, *CLONE, HTTPS, "the old password", *ACCOUNT, RESTART))
    assert r.rc == 0, r.err
    assert computer.settings()["postgres"]["resultbasekeysv1"]["pw"] == "the old password"


def test_passwords_differ(computer):
    """[Unhappy] asks again"""
    account = ("y", EMAIL, PASSWORD, "other", EMAIL, PASSWORD, PASSWORD)
    r = computer.run(typed=typed(account=account))
    assert r.rc == 0, r.err
    assert "The passwords are not the same" in r.out
    assert sum("add_admin" in call for call in r.calls) == 1
