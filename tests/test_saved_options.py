"""public/prism.sh and public/lente.sh remember their options (a09-lente#133).

The fake docker keeps the running container in a file, and logs the commands that change
something.
"""
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

PUBLIC = Path(__file__).resolve().parents[1] / "public"
SERVER = "192.168.0.10"
IMAGE = {"prism": "sistemicorp/prismng", "lente": "sistemicorp/lente"}
OTHER = {"prism": "Lente", "lente": "Prism"}
NO_CONTAINER = ""
SETTINGS = "settings.json"
SOCKET = "/var/run/docker.sock"

FAKE_DOCKER = r"""#!/bin/bash
case "$1 $2" in
  "ps -aq") [[ $4 == "name=^${UPDATE}_update$" ]] && echo 123; exit 0;;
  "inspect "*) if [[ $4 == *Mounts* ]]; then
      sed -n 's|.* -v \([^ ]*\):/app/public .*|\1|p' running 2> /dev/null; exit 0
    fi
    [[ -s running ]] && echo true; exit 0;;
  "image inspect") [[ $3 != "$MISSING_IMAGE" ]]; exit;;
esac
echo "$*" >> docker.log
case "$1" in
  pull) [[ $2 != "$MISSING_IMAGE" ]]; exit;;
  stop) : > running;;
  run) [[ -n $RUN_FAILS ]] && exit 125; [[ $2 == -d ]] && echo "$*" > running;;
esac
exit 0
"""

# prism.sh gets the image of Lente with Python, see test_prism_image.py
FAKE_PYTHON = """#!/bin/bash
cat > /dev/null
tag="${@: -1}"
docker pull "sistemicorp/prismng${tag:+:$tag}"
"""


def make_helper(tmp_path, name):
    """Object with run(args...) and the state it leaves in tmp_path, the public folder"""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    saved, running, log = (tmp_path / f for f in (f".{name}_options", "running", "docker.log"))

    def fake_command(command, text):
        (bin_dir / command).write_text(text)
        (bin_dir / command).chmod(0o755)

    def run(*args, **env):
        env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", **env}
        log.unlink(missing_ok=True)
        r = subprocess.run([PUBLIC / f"{name}.sh", *args], env=env, cwd=tmp_path,
                           capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=10)
        return SimpleNamespace(rc=r.returncode, out=r.stdout, err=r.stderr,
                               docker=log.read_text().splitlines() if log.exists() else [])

    (tmp_path / SETTINGS).write_text("{}")
    fake_command("docker", FAKE_DOCKER)
    fake_command("python3", FAKE_PYTHON)
    return SimpleNamespace(
        run=run, name=name, image=IMAGE[name], saved=saved, settings=tmp_path / SETTINGS,
        fake_command=fake_command,
        required=[f"--server={SERVER}"] if name == "prism" else [],
        container=lambda: running.read_text().strip() if running.exists() else NO_CONTAINER)


@pytest.fixture(params=["prism", "lente"])
def helper(tmp_path, request):
    return make_helper(tmp_path, request.param)


@pytest.fixture
def prism(tmp_path):
    return make_helper(tmp_path, "prism")


# --- used again ---

@pytest.mark.parametrize("command", ["start", "update"])
def test_same_container_without_options(helper, command):
    held = f"{helper.image}:v1"
    first = helper.run(*helper.required, "--restart=always", f"--image={held}", "start")
    container = helper.container()
    assert first.rc == 0
    assert "--restart=always" in container and held in container

    again = helper.run(command)
    assert again.rc == 0
    assert f"stop {helper.name}" in again.docker
    assert helper.container() == container


def test_prism_server_and_hostname_are_saved(prism):
    prism.run("-s", SERVER, "-h", "line1-01", "start")
    prism.run("start")
    assert f"LENTEIP={SERVER}" in prism.container()
    assert "--hostname=line1-01" in prism.container()


def test_enroll_saves_the_options_for_start(prism):
    assert prism.run(f"--server={SERVER}", "enroll").rc == 0
    assert prism.run("start").rc == 0
    assert f"LENTEIP={SERVER}" in prism.container()


def test_given_option_replaces_the_saved_one(helper):
    helper.run(*helper.required, "--restart=always", "start")
    helper.run("--restart=no", "start")
    helper.run("start")
    assert "--restart" not in helper.container()


def test_start_shows_where_options_are_from(helper):
    helper.run(*helper.required, "--restart=always", "start")
    out = helper.run(f"--image={helper.image}:v1", "start").out
    assert "restart = always (saved)" in out
    assert f"image = {helper.image}:v1 (given, held at this image" in out


# --- update ---

def test_update_does_not_start_a_stopped_container(helper):
    """[Edge]"""
    helper.run(*helper.required, "start")
    helper.run("stop")
    r = helper.run("update")
    assert r.rc == 0
    assert "was not running" in r.out
    assert helper.container() == NO_CONTAINER


# --- held at a version ---

@pytest.mark.parametrize("clear", ["latest", "{image}", "{image}:latest"])
def test_clear_held_version(helper, clear):
    """[Edge] back to latest, also for the commands after it"""
    helper.run(*helper.required, f"--image={helper.image}:v1", "start")
    r = helper.run(f"--image={clear.format(image=helper.image)}", "update")
    assert f"pull {helper.image}" in r.docker
    assert "image=" not in helper.saved.read_text()
    helper.run("start")
    assert helper.container().split()[-1] == helper.image


# --- nothing is changed after an error ---

@pytest.mark.parametrize("command", ["start", "update"])
@pytest.mark.parametrize("content", [
    "restart=always\nrestart=no\n", "restart=sometimes\n", "restart\n", "bad=1\n", "\n",
    "image=--privileged\n", "image=$(touch hacked)\n", "restart=always\r\n"])
def test_damaged_file(helper, content, command):
    """[Unhappy] the running container is not stopped, and the file is not run"""
    helper.run(*helper.required, "start")
    container = helper.container()
    helper.saved.write_text(content)
    r = helper.run(*helper.required, command)
    assert r.rc == 1
    assert f"{helper.saved.name} line " in r.err
    assert r.docker == []
    assert helper.container() == container
    assert not (helper.saved.parent / "hacked").exists()


def test_stop_with_a_damaged_file(helper):
    """[Edge]"""
    helper.run(*helper.required, "start")
    helper.saved.write_text("damaged")
    assert helper.run("stop").rc == 0
    assert helper.container() == NO_CONTAINER


@pytest.mark.parametrize("option", ["--restart=", "--restart=sometimes", "--image=", "--image=a b",
                                    "--server=256.0.0.1", "--server=lente", "--hostname=a:b"])
def test_given_value_not_valid(prism, option):
    """[Unhappy]"""
    prism.run(f"--server={SERVER}", "start")
    saved = prism.saved.read_text()
    r = prism.run(option, "start")
    assert r.rc == 1
    assert "is not valid" in r.err
    assert r.docker == []
    assert prism.saved.read_text() == saved


@pytest.mark.parametrize("command", ["start", "update"])
def test_image_that_does_not_exist(helper, command):
    """[Unhappy] the container keeps running, and the image is not saved"""
    helper.run(*helper.required, "start")
    container = helper.container()
    wrong = f"{helper.image}:wrong"
    r = helper.run(f"--image={wrong}", command, MISSING_IMAGE=wrong)
    assert r.rc == 1
    assert "The image was not downloaded" in r.err
    assert helper.container() == container
    assert not helper.saved.exists() or wrong not in helper.saved.read_text()


def test_failed_start_does_not_save(helper):
    """[Unhappy]"""
    assert helper.run(*helper.required, "--restart=always", "start", RUN_FAILS="1").rc == 1
    assert not helper.saved.exists()


@pytest.mark.parametrize("command", ["start", "enroll"])
def test_no_file_and_no_server(prism, command):
    """[Edge]"""
    r = prism.run(command)
    assert r.rc == 1
    assert "--server" in r.err
    assert r.docker == []


# --- while Prism or Lente replaces itself (a09-lente#129) ---

@pytest.mark.parametrize("command", ["start", "update", "enroll"])
def test_update_in_progress(helper, command):
    """[Unhappy] nothing is changed"""
    if command == "enroll" and helper.name == "lente":
        pytest.skip("lente.sh has no enroll")
    helper.run(*helper.required, "start")
    before = helper.container()
    r = helper.run("--restart=always", command, UPDATE=helper.name)
    assert r.rc == 1
    assert "in progress" in r.err and f"./{helper.name}.sh stop" in r.err
    assert r.docker == []
    assert helper.container() == before
    assert "restart" not in helper.saved.read_text()


def test_stop_cancels_the_update(helper):
    """[Edge] first the update, else it starts the container again"""
    helper.run(*helper.required, "start")
    r = helper.run("stop", UPDATE=helper.name)
    assert r.rc == 0
    assert r.docker.index(f"rm -f {helper.name}_update") < r.docker.index(f"stop {helper.name}")
    assert helper.container() == NO_CONTAINER


needs_docker = pytest.mark.skipif(not Path(SOCKET).is_socket(), reason="no Docker here")


@needs_docker
def test_prism_gets_the_docker_socket(prism):
    prism.run(f"--server={SERVER}", "start")
    assert f"{SOCKET}:{SOCKET}" in prism.container()


@needs_docker
@pytest.mark.parametrize("settings, has_socket", [
    ('  "root_authority": false,', True),
    ('{"root_authority":false}', True),
    ('  "root_authority": true,  // not "false"', False),
    ('  // "root_authority": false', False),  # [Edge] a comment
    ("", False),                              # [Edge]
])
def test_only_a_downstream_lente_gets_the_docker_socket(tmp_path, settings, has_socket):
    lente = make_helper(tmp_path, "lente")
    (tmp_path / "settings.json").write_text(settings)
    lente.run("start")
    assert (SOCKET in lente.container()) == has_socket


# --- a new clone has no settings.json (scripts#92) ---

@pytest.mark.parametrize("command", ["start", "update", "enroll"])
def test_no_settings(helper, command):
    """[Unhappy] nothing is downloaded, stopped or saved"""
    if command == "enroll" and helper.name == "lente":
        pytest.skip("lente.sh has no enroll")
    helper.run(*helper.required, "start")
    container, saved = helper.container(), helper.saved.read_text()
    helper.settings.unlink()
    r = helper.run("--restart=always", command, MISSING_IMAGE=helper.image)
    assert r.rc == 1
    assert "no settings.json" in r.err and "install.sh" in r.err
    assert r.docker == []
    assert helper.container() == container and helper.saved.read_text() == saved


@pytest.mark.parametrize("server, with_lente, without", [
    ([], True, True), ([f"--server={SERVER}"], True, False), (["--server=none"], False, True)])
def test_no_settings_says_what_to_do(prism, server, with_lente, without):
    """[Unhappy] a new clone, there are no saved options"""
    prism.settings.unlink()
    r = prism.run(*server, "start")
    assert r.rc == 1
    assert ("install.sh" in r.err, "prism.sh admin" in r.err) == (with_lente, without)
    assert r.docker == [] and not prism.saved.exists()


def test_no_settings_of_an_installed_lente(tmp_path):
    """[Unhappy] a new file would have another site_key than the stations"""
    lente = make_helper(tmp_path, "lente")
    lente.settings.unlink()
    assert "from your backup" in lente.run("start").err


def test_update_without_settings_when_stopped(helper):
    """[Edge] it does not start it, so it needs none.  Prism only asks Lente with them"""
    helper.settings.unlink()
    server = ["--server=none"] if helper.name == "prism" else []
    assert helper.run(*server, "update").rc == 0
    assert helper.container() == NO_CONTAINER


def test_stop_without_settings(helper):
    """[Edge]"""
    helper.run(*helper.required, "start")
    helper.settings.unlink()
    assert helper.run("stop").rc == 0
    assert helper.container() == NO_CONTAINER


# --- the demo site_key of older versions (a09-lente#152) ---

@pytest.mark.parametrize("text, warns", [
    ('{"demo": true,\n  "site_key": "demo-site-key-change-me"}', True),
    ('{"site_key": "the key of this site"} // was "demo-site-key-change-me"', False),
    ('{\n  // "site_key": "demo-site-key-change-me",\n "site_key": "the key of this site"}', False),
])
def test_demo_site_key(helper, text, warns):
    """[Unhappy] a warning with the solution, a station can still be started"""
    helper.settings.write_text(text)
    r = helper.run(*helper.required, "start")
    assert r.rc == 0 and helper.container() != NO_CONTAINER
    assert ("demo placeholder" in r.err and "token_urlsafe" in r.err) == warns


# --- others ---

def test_macos_has_no_linux_options(prism):
    """With a fake uname, and an ip command that fails if it is used"""
    prism.fake_command("uname", "#!/bin/bash\necho Darwin\n")
    prism.fake_command("ip", "#!/bin/bash\ntouch ip_used\n")
    assert prism.run(f"--server={SERVER}", "start").rc == 0
    for linux_only in ("/dev", "dbus", "--privileged", "audio", "HOSTIP", "docker.sock"):
        assert linux_only not in prism.container()
    assert not (prism.saved.parent / "ip_used").exists()


# --- Prism and Lente on one computer ---

@pytest.mark.parametrize("command", ["start", "update", "enroll"])
def test_folder_of_the_other_one(helper, command):
    """[Unhappy] nothing is changed, and the message says how to go on"""
    if command == "enroll" and helper.name == "lente":
        pytest.skip("lente.sh has no enroll")
    other = OTHER[helper.name]
    other_saved = helper.saved.with_name(f".{other.lower()}_options")
    other_saved.write_text("restart=always\n")
    r = helper.run(*helper.required, command)
    assert r.rc == 1
    assert f"{other} uses this folder" in r.err and f"delete {other_saved.name}" in r.err
    assert r.docker == []
    assert not helper.saved.exists()

    other_saved.unlink()
    assert helper.run(*helper.required, command).rc == 0


def test_stop_in_the_folder_of_the_other_one(helper):
    """[Edge] a Prism that has to move can be stopped"""
    helper.run(*helper.required, "start")
    helper.saved.with_name(f".{OTHER[helper.name].lower()}_options").write_text("")
    assert helper.run("stop").rc == 0
    assert helper.container() == NO_CONTAINER


# --- a second folder, for development ---

@pytest.mark.parametrize("command", ["start", "update", "stop"])
def test_warns_about_the_container_of_another_folder(helper, command):
    """It is replaced, and the message says how to go back"""
    helper.run(*helper.required, "start")
    running = helper.saved.with_name("running")
    here = str(helper.saved.parent)
    running.write_text(running.read_text().replace(f"{here}:", "/home/me/prism/public:"))
    r = helper.run(command)
    assert r.rc == 0
    assert "WARNING" in r.err
    assert f"cd /home/me/prism/public && ./{helper.name}.sh start" in r.err


@pytest.mark.parametrize("prefix", ["", "/host_mnt"])
def test_no_warning_in_the_same_folder(helper, prefix):
    """[Edge] also not with the path that Docker Desktop on macOS shows"""
    assert "WARNING" not in helper.run(*helper.required, "start").err
    running = helper.saved.with_name("running")
    here = str(helper.saved.parent)
    running.write_text(running.read_text().replace(f"{here}:", f"{prefix}{here}:"))
    assert "WARNING" not in helper.run("start").err


@pytest.mark.parametrize("server, has_file, told", [
    ("none", True, True), ("none", False, False), (SERVER, True, False)])
def test_settings_of_lente_without_lente(tmp_path, server, has_file, told):
    """a09-lente#150: Prism goes on with the settings that its Lente had for it"""
    prism = make_helper(tmp_path, "prism")
    if has_file:
        (tmp_path / "station_settings.json").write_text("{}")
    r = prism.run(f"--server={server}", "start")
    assert r.rc == 0
    assert ("station_settings.json" in r.out) is told


def test_common_part_is_the_same():
    """prism.sh is copied to a station alone, so it can't share a file with lente.sh"""
    prism_sh, lente_sh = ((PUBLIC / f"{n}.sh").read_text().split("# --- common")[1]
                          .split("# --- end of common")[0] for n in ("prism", "lente"))
    assert prism_sh == lente_sh


@pytest.mark.parametrize("name", [".prism_options", ".lente_options", ".update_result.json",
                                  SETTINGS, "station_settings.json"])
def test_not_in_git(name):
    r = subprocess.run(["git", "check-ignore", "-q", PUBLIC / name], cwd=PUBLIC)
    assert r.returncode == 0
