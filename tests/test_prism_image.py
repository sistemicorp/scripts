"""prism.sh gets the Prism image from Lente (a09-lente#130).

FakeLente makes the offers.  The fake docker logs its commands, and its "pull" gets one path of
the registry through the address that prism.sh gives it.
"""
import hashlib
import hmac
import json
import re
import os
import sqlite3
import ssl
import subprocess
import threading
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest

PRISM_SH = Path(__file__).resolve().parents[1] / "public" / "prism.sh"
IMAGE = "sistemicorp/prismng"
DIGEST = "sha256:" + "a" * 64
SERVER = "127.0.0.1"
SITE_KEY = "site-a-key-0123456789"
# from core/site_key.py of Lente, for SITE_KEY
DEPLOYMENT_KEY = bytes.fromhex(
    "64c415622c8d03603c4307329536a2ce41589b9c4fa77919d29319b2eb6dc507")
SETTINGS = """{
  // a comment, "with": "quotes"
  "site_key": "%s", /* another
  one */
  "url": "http://not.a.comment",
  "use_https": %s,
  %s
}
"""

FAKE_DOCKER = """#!/bin/bash
echo "$*" >> docker.log
case "$1 $2" in
  "inspect "*) echo true;;
  "image inspect") [[ -n $HAS_IMAGE ]]; exit;;
  "info "*) pwd;;
  "pull 127.0.0.1:"*) name=${2%%/*}
    curl -sf --max-time 5 "http://$name/v2/" > pulled || exit 1;;
esac
[[ $1 != "$FAILS" ]]
"""


class FakeLente(ThreadingHTTPServer):
    def __init__(self):
        super().__init__((SERVER, 0), Handler)
        self.key = DEPLOYMENT_KEY
        self.offer = {"product": "Prism", "repository": IMAGE, "number": 1, "version": "0.9.111",
                      "digest": DIGEST, "size": 1000, "files": {}}
        self.busy = []        # Retry-After of the next replies
        self.missing = False  # the version is not in the library
        self.nonce = None     # None: the one of the request
        self.asked = []       # version of each request for an offer
        self.requests = []
        threading.Thread(target=self.serve_forever, args=(0.01,), daemon=True).start()

    def reply(self, url):
        """:return: (status code, headers, dict)"""
        self.requests.append(url.path)
        if url.path == "/v2/":
            return 200, {}, {"registry": True}
        query = parse_qs(url.query)
        self.asked.append(query.get("version", [""])[0])
        if self.missing:
            return 404, {}, {"problem": "Prism is not in the library, it has: 0.9.111"}
        if self.busy:
            retry_after = self.busy.pop(0)
            headers = {} if retry_after is None else {"Retry-After": retry_after}
            return 503, headers, {"problem": "Lente is getting the image"}
        nonce = self.nonce or query["nonce"][0]
        text = json.dumps({"nonce": nonce, **self.offer})
        return 200, {}, {"offer": text,
                         "mac": hmac.new(self.key, text.encode(), hashlib.sha256).hexdigest()}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        status, headers, reply = self.server.reply(urlparse(self.path))
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(json.dumps(reply).encode())

    def log_message(self, *_args):
        pass


@pytest.fixture
def lente():
    server = FakeLente()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def station(tmp_path, lente):
    """The public folder of a station: run(args...), settings(...), and the state it leaves"""
    bin_dir, log = tmp_path / "bin", tmp_path / "docker.log"
    bin_dir.mkdir()
    (bin_dir / "docker").write_text(FAKE_DOCKER)
    (bin_dir / "docker").chmod(0o755)
    port = lente.server_address[1]
    prism_sh = tmp_path / "prism.sh"
    prism_sh.write_text(PRISM_SH.read_text().replace("LENTE_PORT=6595", f"LENTE_PORT={port}"))
    prism_sh.chmod(0o755)

    def settings(site_key=SITE_KEY, use_https=False, more=""):
        (tmp_path / "settings.json").write_text(
            SETTINGS % (site_key, json.dumps(use_https), more))

    def run(*args, **env):
        env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", **env}
        log.unlink(missing_ok=True)
        r = subprocess.run([prism_sh, *args], env=env, cwd=tmp_path, capture_output=True,
                           text=True, stdin=subprocess.DEVNULL, timeout=30)
        docker = log.read_text().splitlines() if log.exists() else []
        return SimpleNamespace(
            rc=r.returncode, out=r.stdout, err=r.stderr,
            pulls=[c for c in docker if c.startswith("pull")],
            tags=[c for c in docker if c.startswith("tag")],
            stopped="stop prism" in docker)

    settings()
    return SimpleNamespace(run=run, settings=settings, folder=tmp_path, saved=tmp_path
                           / ".prism_options", server=f"--server={SERVER}")


def assert_refused(result, text):
    assert result.rc == 1
    assert text in result.err
    assert result.tags == [] and not result.stopped


# --- the image comes from Lente ---

@pytest.mark.parametrize("command", ["start", "update", "enroll"])
def test_image_from_lente(station, lente, command):
    r = station.run(station.server, command)
    assert r.rc == 0, r.err
    [pull], [tag] = r.pulls, r.tags
    name = pull.removeprefix("pull ")
    assert name.startswith("127.0.0.1:") and name.endswith(f"/{IMAGE}@{DIGEST}")
    assert tag == f"tag {name} {IMAGE}"
    assert "/v2/" in lente.requests


@pytest.mark.parametrize("command", ["start", "enroll"])
def test_image_is_here(station, lente, command):
    """[Edge] only update asks Lente for another version"""
    assert station.run(station.server, command, HAS_IMAGE="1").rc == 0
    assert lente.requests == []


def test_enroll_pull(station):
    """[Edge] install.sh asks for the image of Lente, the one that is here can be an old one"""
    r = station.run(station.server, "--pull", "enroll", HAS_IMAGE="1")
    assert r.rc == 0, r.err
    assert len(r.pulls) == 1 and r.tags[0].endswith(IMAGE)
    assert "pull" not in station.saved.read_text()


def test_pull_is_only_for_enroll(station):
    """[Unhappy]"""
    assert_refused(station.run(station.server, "--pull", "start"), "--pull is only for enroll")


@pytest.mark.parametrize("command", ["start", "update", "enroll"])
@pytest.mark.parametrize("tag", ["v0.9.111", "0.9.111"])
def test_version_from_lente(station, lente, command, tag):
    """It gets the tag that was given, so that start finds it"""
    r = station.run(station.server, f"--image={IMAGE}:{tag}", command)
    assert r.rc == 0, r.err
    assert lente.asked == [tag]
    name = r.pulls[0].removeprefix("pull ")
    assert name.endswith(f"@{DIGEST}") and r.tags == [f"tag {name} {IMAGE}:{tag}"]
    assert f"image={IMAGE}:{tag}" in station.saved.read_text()


def test_back_to_the_version_of_lente(station, lente):
    station.run(station.server, f"--image={IMAGE}:v0.9.111", "update")
    r = station.run("--image=latest", "update")
    assert lente.asked == ["v0.9.111", ""]
    assert r.tags[0].endswith(f" {IMAGE}")


def test_lente_gets_the_image_first(station, lente):
    lente.busy = ["0", "0"]
    r = station.run(station.server, "update")
    assert r.rc == 0
    assert r.out.count("waiting") == 1


@pytest.fixture
def certificate(tmp_path):
    """certificate(name) -> (cert file, key file)"""
    def make(name):
        cert, key = tmp_path / f"{name}.pem", tmp_path / f"{name}_key.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2",
                        "-subj", "/CN=prism_lente", "-keyout", key, "-out", cert],
                       check=True, capture_output=True)
        return cert, key
    return make


def use_https(lente, cert, key):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    lente.socket = context.wrap_socket(lente.socket, server_side=True)


def test_https(station, lente, certificate):
    use_https(lente, *certificate("cert"))
    station.settings(use_https=True)
    assert station.run(station.server, "update").rc == 0
    assert "/v2/" in lente.requests


def test_https_wrong_certificate(station, lente, certificate):
    """[Unhappy] refers to test_https"""
    use_https(lente, *certificate("other"))
    certificate("cert")
    station.settings(use_https=True)
    assert_refused(station.run(station.server, "update"), "certificate")
    assert lente.requests == []


# --- the offer is checked ---

def test_other_site_key(station):
    """[Unhappy]"""
    station.settings(site_key="site-b-key-0123456789")
    assert_refused(station.run(station.server, "update"), "site_key")


def test_old_offer(station, lente):
    """[Unhappy] an offer that was recorded before, its MAC is right"""
    lente.nonce = "0" * 32
    assert_refused(station.run(station.server, "update"), "not for this request")


@pytest.mark.parametrize("change", [{"product": "Lente"}, {"repository": "other/image"},
                                    {"digest": "latest"}])
def test_other_offer(station, lente, change):
    """[Unhappy] the MAC is right, but it is not for a Prism"""
    lente.offer.update(change)
    assert_refused(station.run(station.server, "update"), "not for this request")


@pytest.mark.parametrize("site_key, text", [("short", "too short"),
                                            ("demo-site-key-change-me", "demo placeholder")])
def test_site_key_not_valid(station, lente, site_key, text):
    """[Unhappy]"""
    station.settings(site_key=site_key)
    assert_refused(station.run(station.server, "update"), text)
    assert lente.requests == []


def test_offer_of_another_version(station):
    """[Unhappy] somebody on the network changed the request, the MAC is right"""
    assert_refused(station.run(station.server, f"--image={IMAGE}:v0.9.112", "update"),
                   "not for this request")


# --- nothing is changed after an error ---

def test_version_is_not_in_the_library(station, lente):
    """[Unhappy] says what there is, and does not use Docker Hub by itself"""
    lente.missing = True
    r = station.run(station.server, f"--image={IMAGE}:v0.9.1", "update")
    assert_refused(r, "it has: 0.9.111.  --hub")
    assert r.pulls == [] and not station.saved.exists()


def test_lente_has_no_image(station, lente):
    """[Unhappy] says why, and does not wait"""
    lente.busy = [None]
    assert_refused(station.run(station.server, "update"), "Lente is getting the image")


def test_lente_not_reachable(station, lente):
    """[Unhappy]"""
    lente.shutdown()
    lente.server_close()
    assert_refused(station.run(station.server, "update"), "can't be reached")


def test_download_failed(station):
    """[Unhappy] says how to get it without Lente"""
    assert_refused(station.run(station.server, "update", FAILS="pull"), "--hub")


def test_disk_full(station, lente):
    """[Unhappy] nothing is downloaded"""
    lente.offer["size"] = 10 ** 15
    r = station.run(station.server, "update")
    assert_refused(r, "disk space")
    assert r.pulls == []


def test_disk_would_be_critical(station):
    """[Unhappy] the image is small, but the disk_space health check needs all of the disk"""
    station.settings(more='"health_checks": {"disk_space": {"rules": '
                          '[{"free": "100%", "level": "Critical"},]}},')
    assert_refused(station.run(station.server, "update"), "disk space")


@pytest.mark.parametrize("critical, refused", [("100%", True), (None, False)])
def test_disk_rules_of_lente(station, critical, refused):
    """a09-lente#150: they go before those of settings.json"""
    in_file = "1 MB" if refused else "100%"
    station.settings(more='"health_checks": {"disk_space": {"rules": '
                          f'[{{"free": "{in_file}", "level": "Critical"}},]}}}},')
    (station.folder / "station_settings.json").write_text(json.dumps({"settings": {
        "health_checks.disk_space": {"enable": True, "critical": critical, "warn": None}}}))
    r = station.run(station.server, "update")
    if refused:
        assert_refused(r, "disk space")
    else:
        assert r.rc == 0, r.err


def _critical_free(tmp_path, monkeypatch, script, product):
    """:return: critical_free() of the script, in an empty folder"""
    monkeypatch.chdir(tmp_path)
    text = (PRISM_SH.parent / f"{script}.sh").read_text()
    functions = {"json": json, "re": re, "sqlite3": sqlite3, "closing": closing,
                 "PRODUCT": product}
    exec("\n".join(line for line in text.splitlines() if line.startswith(
        ("CRITICAL_FREE =", "STATION_SETTINGS_FILE =", "LENTE_DB_FILE =", "PRISM, ", "UNITS ="))),
        functions)
    exec(text[text.index("def saved_disk_check"):text.index("def check_disk")], functions)
    return functions["critical_free"]


@pytest.mark.parametrize("script, product, check, total, limit", [
    ("prism", "Prism", None, 1000, 50),  # no rules: 5%
    ("lente", "Lente", None, 1000, 50),
    ("prism", "Prism", {"enable": False}, 1000, 0),
    ("prism", "Prism", {"rules": []}, 1000, 0),
])
def test_disk_rules_without_settings(tmp_path, monkeypatch, script, product, check, total, limit):
    """The same as the defaults of the health check in Prism and Lente"""
    settings = {} if check is None else {"health_checks": {"disk_space": check}}
    assert _critical_free(tmp_path, monkeypatch, script, product)(settings, total) == limit


@pytest.mark.parametrize("value, limit", [
    ({"enable": True, "critical": "2%", "warn": "20%"}, 20),
    ({"enable": True, "critical": None}, 0),
    ({"enable": False, "critical": "2%"}, 0),
    ("damaged", 50),  # [Unhappy] the default
    (None, 50)])
def test_disk_rules_of_the_settings_page(tmp_path, monkeypatch, value, limit):
    """a09-lente#151: lente.sh reads them from stations.sqlite, and none from settings.json"""
    critical_free = _critical_free(tmp_path, monkeypatch, "lente", "Lente")
    with closing(sqlite3.connect(tmp_path / "stations.sqlite")) as db, db:
        db.execute("CREATE TABLE setting_value (scope, computer, name, value)")
        of_prisms = '{"enable": true, "critical": "90%"}'
        rows = [("prism", "", "health_checks.disk_space", of_prisms)]
        if value is not None:
            rows.append(("lente", "", "health_checks.disk_space", json.dumps(value)))
        db.executemany("INSERT INTO setting_value VALUES (?, ?, ?, ?)", rows)
    in_file = {"health_checks": {"disk_space": {"rules": [{"free": "80%", "level": "Critical"}]}}}
    assert critical_free(in_file, 1000) == limit


def test_same_disk_rules_in_both_scripts():
    def _code(script):
        text = (PRISM_SH.parent / f"{script}.sh").read_text()
        return text[text.index("def saved_disk_check"):text.index("def check_disk")]
    assert _code("prism") == _code("lente")


def test_no_settings(station):
    """[Unhappy]"""
    (station.folder / "settings.json").unlink()
    assert_refused(station.run(station.server, "update"), "settings.json")


# --- not from Lente ---

def test_from_docker_hub(station, lente):
    """--hub: still the version that Lente offers, and it is not saved"""
    r = station.run(station.server, "--hub", "update")
    assert r.rc == 0
    assert r.pulls == [f"pull {IMAGE}@{DIGEST}"]
    assert "/v2/" not in lente.requests
    assert "hub" not in station.saved.read_text()


@pytest.mark.parametrize("args, pulled", [
    (["--server=none"], IMAGE),
    (["--server=none", f"--image={IMAGE}:v1"], f"{IMAGE}:v1"),
    ([f"--server={SERVER}", "--hub", f"--image={IMAGE}:v1"], f"{IMAGE}:v1"),
    ([f"--server={SERVER}", f"--image={IMAGE}@{DIGEST}"], f"{IMAGE}@{DIGEST}"),
    ([f"--server={SERVER}", "--image=prism:dev"], "prism:dev")])
def test_lente_is_not_asked(station, lente, args, pulled):
    """[Edge] a Prism without a Lente, a version from Docker Hub, or another image"""
    assert station.run(*args, "update").pulls == [f"pull {pulled}"]
    assert lente.requests == []


@pytest.mark.parametrize("args, pulled", [([], f"{IMAGE}@{DIGEST}"),
                                          ([f"--image={IMAGE}:v1"], f"{IMAGE}:v1")])
def test_macos_uses_docker_hub(station, args, pulled):
    """[Edge] with a fake uname, Docker may not reach 127.0.0.1 of a Mac"""
    uname = station.folder / "bin" / "uname"
    uname.write_text("#!/bin/bash\necho Darwin\n")
    uname.chmod(0o755)
    assert station.run(station.server, *args, "update").pulls == [f"pull {pulled}"]
