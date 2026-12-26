"""lente.sh update of a downstream Lente gets the image of the Lente above it (a09-lente#132).

The check of the offer is the same text as in prism.sh, its errors are in test_prism_image.py.
"""
import json
import os
import subprocess
from types import SimpleNamespace

import pytest
from test_prism_image import DIGEST, FAKE_DOCKER, PRISM_SH, SITE_KEY, FakeLente

LENTE_SH = PRISM_SH.parent / "lente.sh"
IMAGE = "sistemicorp/lente"
RUNNING = {"IS_RUNNING": "1"}
FAKE_DOCKER_LENTE = FAKE_DOCKER.replace('case "$1 $2" in', """case "$1 $2" in
  "ps "*) [[ -n $IS_RUNNING && $* == *'^lente$'* ]] && echo 0123;;""")


@pytest.fixture
def own_lente():
    """The Lente of this computer, it has the images of the Lente above it"""
    server = FakeLente()
    server.offer |= {"product": "Lente", "repository": IMAGE}
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def update(tmp_path, own_lente):
    """update(root_authority, *args) in the public folder of a Lente -> its result and pulls"""
    bin_dir, log = tmp_path / "bin", tmp_path / "docker.log"
    bin_dir.mkdir()
    (bin_dir / "docker").write_text(FAKE_DOCKER_LENTE)
    (bin_dir / "docker").chmod(0o755)
    lente_sh = tmp_path / "lente.sh"
    lente_sh.write_text(LENTE_SH.read_text().replace(
        "LENTE_PORT=6595", f"LENTE_PORT={own_lente.server_address[1]}"))
    lente_sh.chmod(0o755)

    def run(root_authority, *args, **env):
        (tmp_path / "settings.json").write_text(json.dumps(
            {"site_key": SITE_KEY, "root_authority": root_authority}, indent=2))
        env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", **env}
        r = subprocess.run([lente_sh, *args, "update"], env=env, cwd=tmp_path, timeout=30,
                           capture_output=True, text=True, stdin=subprocess.DEVNULL)
        docker = log.read_text().splitlines()
        return SimpleNamespace(rc=r.returncode, err=r.stderr,
                               pulls=[c for c in docker if c.startswith("pull")],
                               tags=[c for c in docker if c.startswith("tag")])
    return run


@pytest.mark.parametrize("args, asked, tagged", [
    ([], "", IMAGE),
    ([f"--image={IMAGE}:v0.9.111"], "v0.9.111", f"{IMAGE}:v0.9.111")])
def test_downstream_lente(update, own_lente, args, asked, tagged):
    r = update(False, *args, **RUNNING)
    assert r.rc == 0, r.err
    name = r.pulls[0].removeprefix("pull ")
    assert name.startswith("127.0.0.1:") and name.endswith(f"/{IMAGE}@{DIGEST}")
    assert r.tags == [f"tag {name} {tagged}"]
    assert own_lente.asked == [asked]


def test_hub(update, own_lente):
    r = update(False, "--hub", **RUNNING)
    assert r.rc == 0, r.err
    assert r.pulls == [f"pull {IMAGE}"] and own_lente.requests == []


def test_root_lente(update, own_lente):
    """There is no Lente above it"""
    r = update(True, **RUNNING)
    assert r.rc == 0, r.err
    assert r.pulls == [f"pull {IMAGE}"] and own_lente.requests == []


def test_another_image(update, own_lente):
    """[Edge] an image of the site itself is not in the library"""
    assert update(False, "--image=me/lente:test", **RUNNING).pulls == ["pull me/lente:test"]
    assert own_lente.requests == []


def test_lente_does_not_run(update):
    """[Unhappy] it has the images of the Lente above it"""
    r = update(False)
    assert r.rc != 0 and "Lente must run" in r.err and "--hub" in r.err
    assert r.pulls == []


def test_offer_for_prism(update, own_lente):
    """[Unhappy] refers to test_downstream_lente"""
    own_lente.offer["product"] = "Prism"
    r = update(False, **RUNNING)
    assert r.rc != 0 and r.pulls == []
