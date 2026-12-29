"""prism.sh admin, the first account of a Prism without Lente (a08-prismNG#79).

The fake docker logs its command lines, and runs no container.  ADMIN_RC is the exit code of
add_admin in the image.
"""
import json
import os
import re
import stat
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

PUBLIC = Path(__file__).resolve().parents[1] / "public"
EMAIL = "me@example.com"
PASSWORD = "correct horse battery"
IMAGE = "sistemicorp/prismng"
LENTE_IP = "192.168.0.10"
OLD_IMAGE_RC = 3
SITE_KEY_MIN_LEN = 16
# the file that was in git before scripts#92, a repo of a client can still have it
OLD_EXAMPLE = '{\n  // demo mode\n  "demo": true,\n  "site_key": "demo-site-key-change-me",\n}\n'
ANY_SETTINGS = '{"site_key": "the key of this site"} // mine\n'

FAKE_DOCKER = r"""#!/bin/bash
case "$1 $2" in
  "ps "*) exit 0;;
  "inspect "*) [[ -n $RUNNING ]] && echo true; exit 0;;
  "image inspect") [[ -z $NO_IMAGE ]]; exit;;
esac
echo "$*" >> "$DOCKER_LOG"
case "$1" in
  pull) exit ${PULL_RC:-0};;
  run) cat > "$DOCKER_LOG.stdin"; exit ${ADMIN_RC:-0};;
esac
"""


@pytest.fixture
def prism(tmp_path):
    """run(args..., NAME=value of the fake docker) in a new public folder"""
    public, bin_dir, log = (tmp_path / name for name in ("public", "bin", "docker.log"))
    public.mkdir()
    bin_dir.mkdir()
    (bin_dir / "docker").write_text(FAKE_DOCKER)
    (bin_dir / "docker").chmod(0o755)

    def run(*args, **env):
        log.unlink(missing_ok=True)
        r = subprocess.run([PUBLIC / "prism.sh", *args], cwd=public, input=PASSWORD + "\n",
                           env={**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}",
                                "DOCKER_LOG": str(log), **env},
                           capture_output=True, text=True, timeout=10)
        return SimpleNamespace(rc=r.returncode, out=r.stdout, err=r.stderr,
                               docker=log.read_text().splitlines() if log.exists() else [])

    return SimpleNamespace(run=run, public=public, settings=public / "settings.json",
                           options=public / ".prism_options",
                           stdin=lambda: Path(f"{log}.stdin").read_text(),
                           files=lambda: sorted(p.name for p in public.iterdir()))


def new_settings_of_install_sh():
    text = (PUBLIC / "install.sh").read_text()
    scope = {}
    exec(re.search(r"^NEW_SETTINGS = \{.*?\}\}\}$", text, re.S | re.M)[0], scope)
    return scope["NEW_SETTINGS"]


def test_new_folder(prism):
    r = prism.run("admin", EMAIL)
    assert r.rc == 0
    assert prism.files() == ["settings.json"]
    assert len(r.docker) == 1 and r.docker[0].endswith(f"prism_app.common.add_admin {EMAIL}")
    assert f"-v {prism.public}:/app/public" in r.docker[0]
    assert "with the one of Lente" in r.out
    assert "./prism.sh --server=none start" in r.out


def test_settings_are_those_of_install_sh(prism):
    prism.run("admin", EMAIL)
    settings = json.loads(prism.settings.read_text())
    assert len(settings.pop("site_key")) >= SITE_KEY_MIN_LEN
    expected = new_settings_of_install_sh()
    del expected["demo"]  # off is the default
    assert settings == expected
    assert stat.S_IMODE(prism.settings.stat().st_mode) == 0o600


def test_each_site_key_is_another_one(prism):
    keys = set()
    for _ in range(2):
        prism.run("admin", EMAIL)
        keys.add(json.loads(prism.settings.read_text())["site_key"])
        prism.settings.unlink()
    assert len(keys) == 2


def test_start_after_admin(prism):
    """A new clone: start says that admin is needed, then it starts"""
    r = prism.run("--server=none", "start")
    assert r.rc == 1 and "prism.sh admin" in r.err
    assert r.docker == [] and prism.files() == []
    assert prism.run("admin", EMAIL).rc == 0
    r = prism.run("--server=none", "start")
    assert r.rc == 0, r.err
    assert r.docker[-1].startswith("run -d")


def test_password_is_only_on_stdin(prism):
    r = prism.run("admin", EMAIL)
    assert prism.stdin() == PASSWORD + "\n"
    assert PASSWORD not in r.out + r.err + "".join(r.docker)


@pytest.mark.parametrize("text", [ANY_SETTINGS, OLD_EXAMPLE])
def test_settings_that_exist_are_not_changed(prism, text):
    """[Edge]"""
    prism.settings.write_text(text)
    before = prism.settings.stat()
    r = prism.run("admin", EMAIL)
    assert r.rc == 0
    assert "site_key" not in r.out
    assert prism.settings.read_text() == text
    assert prism.settings.stat().st_mode == before.st_mode


def test_running_prism_is_not_stopped(prism):
    """[Edge]"""
    prism.settings.write_text(ANY_SETTINGS)
    prism.options.write_text("server=none\n")
    r = prism.run("admin", EMAIL, RUNNING="yes")
    assert r.rc == 0
    assert [line.split()[0] for line in r.docker] == ["run"]
    assert "Start Prism" not in r.out
    assert prism.options.read_text() == "server=none\n"


@pytest.mark.parametrize("args", [("admin", "--reset", EMAIL), ("admin", EMAIL, "--reset"),
                                  ("--reset", "admin", EMAIL)])
def test_reset(prism, args):
    r = prism.run(*args)
    assert r.rc == 0
    assert r.docker[0].endswith(f"prism_app.common.add_admin --reset {EMAIL}")


def test_account_is_refused(prism):
    """[Unhappy] a short password for example, nothing is left behind"""
    r = prism.run(f"--image={IMAGE}:v1", "admin", EMAIL, ADMIN_RC="1")
    assert r.rc == 1
    assert "Nothing was changed" in r.err
    assert prism.files() == []


@pytest.mark.parametrize("options, flags, hint", [
    (None, [], "./prism.sh --server=none update"),
    ("server=none\n", [], "./prism.sh update"),
    ("server=none\n", ["-i", f"{IMAGE}:v1"], "./prism.sh --image=latest update"),
])
def test_old_image(prism, options, flags, hint):
    """[Unhappy] says how to update"""
    if options:
        prism.options.write_text(options)
    before = prism.files()
    r = prism.run(*flags, "admin", EMAIL, ADMIN_RC=str(OLD_IMAGE_RC))
    assert r.rc == 1
    assert "too old" in r.err and hint in r.err
    assert prism.files() == before


def test_no_image(prism):
    """[Edge] a new computer, without --server"""
    r = prism.run("admin", EMAIL, NO_IMAGE="yes")
    assert r.rc == 0
    assert r.docker[0] == f"pull {IMAGE}"
    assert r.docker[1].startswith("run ")


def test_no_image_and_no_internet(prism):
    """[Unhappy]"""
    r = prism.run("admin", EMAIL, NO_IMAGE="yes", PULL_RC="1")
    assert r.rc == 1
    assert r.docker == [f"pull {IMAGE}"]
    assert prism.files() == []


def test_folder_of_lente(prism):
    """[Unhappy]"""
    (prism.public / ".lente_options").write_text("")
    r = prism.run("admin", EMAIL)
    assert r.rc == 1
    assert "Lente uses this folder" in r.err
    assert r.docker == []
    assert prism.files() == [".lente_options"]


def test_prism_with_a_lente(prism):
    """[Edge] the way in when Lente can't be used"""
    prism.settings.write_text(ANY_SETTINGS)
    prism.options.write_text(f"server={LENTE_IP}\n")
    r = prism.run("admin", EMAIL)
    assert r.rc == 0
    assert "Sync Users" in r.out


@pytest.mark.parametrize("flags", [[], [f"--server={LENTE_IP}"]])
def test_no_settings_with_a_lente(prism, flags):
    """[Unhappy] a new site_key would be another one than that of Lente"""
    if not flags:
        prism.options.write_text(f"server={LENTE_IP}\n")
    before = prism.files()
    r = prism.run(*flags, "admin", EMAIL)
    assert r.rc == 1
    assert "install.sh" in r.err
    assert r.docker == []
    assert prism.files() == before


def test_flags_are_saved(prism):
    r = prism.run("--server=none", "admin", EMAIL)
    assert r.rc == 0
    assert prism.options.read_text() == "server=none\n"
    assert "Start Prism with: ./prism.sh start" in r.out


@pytest.mark.parametrize("args", [("admin",), ("admin", "--reset"), ("admin", EMAIL, "b@c.de"),
                                  ("start", EMAIL), ("--reset", "start")])
def test_bad_command_line(prism, args):
    """[Unhappy]"""
    r = prism.run(*args)
    assert r.rc == 1
    assert r.docker == []
    assert prism.files() == []
