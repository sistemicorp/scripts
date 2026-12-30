"""public/proxy/proxy.sh makes settings.json for a new Lente (scripts#92).

The fake docker logs its command lines, and runs proxy_config.py with this Python.
The checks of proxy_config.py are tested in a09-lente.
"""
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("jstyleson", reason="assistant/requirements.txt is not installed")

PUBLIC = Path(__file__).resolve().parents[1] / "public"
IMAGE = "lente:test"
# domain, origins, LAN address, CDN ranges, image
ANSWERS = "\n".join(["lente.example.com", "https://app1.example.com", "10.0.0.5", "", IMAGE]) + "\n"
SECRET_MIN_LEN = 32
VOLUME = "lente_postgres_data"

FAKE_DOCKER = f"""#!/bin/bash
[[ $1 == ps ]] && exit 0
[[ "$1 $2" == "volume inspect" ]] && {{ [[ $3 == "$HAS_VOLUME" ]]; exit; }}
echo "$*" >> "$DOCKER_LOG"
[[ $* == *proxy_config.py* ]] && exec {sys.executable} proxy_config.py "${{@: -1}}"
exit 0
"""


@pytest.fixture
def lente(tmp_path):
    """run(args..., NAME=value of the fake docker) in the public folder of a new clone"""
    public, bin_dir, log = (tmp_path / name for name in ("public", "bin", "docker.log"))
    shutil.copytree(PUBLIC / "proxy", public / "proxy", ignore=shutil.ignore_patterns(
        ".env", "generated", "letsencrypt", "certbot_www", "__pycache__"))
    shutil.copy(PUBLIC / "openssl_req.cnf", public)
    bin_dir.mkdir()
    (bin_dir / "docker").write_text(FAKE_DOCKER)
    (bin_dir / "docker").chmod(0o755)
    proxy_sh = public / "proxy" / "proxy.sh"
    proxy_sh.write_text(proxy_sh.read_text().replace("rsa:4096", "rsa:2048"))  # faster

    def run(*args, **env):
        log.unlink(missing_ok=True)
        r = subprocess.run([proxy_sh, *args], input=ANSWERS, capture_output=True, text=True,
                           timeout=60, env={**os.environ, "DOCKER_LOG": str(log),
                                            "PATH": f"{bin_dir}:{os.environ['PATH']}", **env})
        return SimpleNamespace(rc=r.returncode, out=r.stdout, err=r.stderr,
                               docker=log.read_text().splitlines() if log.exists() else [])

    def files():
        return sorted(str(p.relative_to(public)) for p in public.rglob("*")
                      if "__pycache__" not in p.parts)

    return SimpleNamespace(run=run, files=files, settings=public / "settings.json")


def test_new_lente(lente):
    r = lente.run("setup", "--test")
    assert r.rc == 0, r.out + r.err
    assert "Setup done" in r.out
    settings = json.loads(lente.settings.read_text())
    site_key, database = settings.pop("site_key"), settings.pop("postgres")["resultbasekeysv1"]
    assert min(len(site_key), len(database["pw"])) >= SECRET_MIN_LEN
    assert site_key != database["pw"]
    assert (database["user"], database["ip"]) == ("postgres", "postgres")
    assert settings == {"use_https": True, "root_authority": True, "result_server_url": None}
    assert stat.S_IMODE(lente.settings.stat().st_mode) == 0o600
    assert site_key not in r.out + r.err and database["pw"] not in r.out + r.err


def test_setup_again(lente):
    """[Edge] the settings are kept, the database is there now"""
    lente.run("setup", "--test")
    before = lente.settings.read_bytes()
    assert lente.run("setup", "--test", HAS_VOLUME=VOLUME).rc == 0
    assert lente.settings.read_bytes() == before


def test_settings_were_lost(lente):
    """[Unhappy] a new password would not be the one of the database"""
    before = lente.files()
    r = lente.run("setup", "--test", HAS_VOLUME=VOLUME)
    assert r.rc == 1
    assert "from your backup" in r.out and "Enter to keep" not in r.out
    assert r.docker == [] and lente.files() == before


def test_start_without_settings(lente):
    """[Unhappy]"""
    lente.run("setup", "--test")
    lente.settings.unlink()
    r = lente.run("start")
    assert r.rc == 1 and "from your backup" in r.out
    assert r.docker == []


def test_demo_site_key(lente):
    """[Unhappy] from an older version, nothing is started"""
    lente.run("setup", "--test")
    settings = json.loads(lente.settings.read_text())
    settings["site_key"] = "demo-site-key-change-me"
    lente.settings.write_text(json.dumps(settings))
    r = lente.run("start")
    assert r.rc == 1 and "demo placeholder" in r.out and "token_urlsafe" in r.out
    assert not any("compose" in call for call in r.docker)


@pytest.mark.parametrize("text", ['{"use_https": true "root_authority": true}', "[]"])
def test_settings_not_valid(lente, text):
    """[Unhappy] a missing comma for example, a message and no traceback"""
    lente.settings.write_text(text)
    r = lente.run("setup", "--test")
    assert r.rc == 1
    assert "PROBLEM: settings.json can't be read" in r.out
    assert "Traceback" not in r.out + r.err
    assert lente.settings.read_text() == text


@pytest.mark.parametrize("args", [(), ("admin_login_code",), ("--all",)])
def test_settings_command(lente, args):
    """a09-lente#151: the way back when no admin can log in"""
    lente.run("setup", "--test")
    r = lente.run("settings", *args)
    assert r.rc == 0
    assert r.docker[-1].endswith(" ".join(("-m web_app.common.reset_settings", *args)))
    assert ("./proxy.sh start" in r.out) == bool(args)
