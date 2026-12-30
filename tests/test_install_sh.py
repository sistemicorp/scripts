"""install.sh installs Prism (sistemicorp/a09-lente#132).

FakeLente serves the offer and the files.  Its prism.sh, and all commands that change the computer,
only write what they are asked to do to calls.log.  What is typed comes from stdin.
"""
import hashlib
import hmac
import json
import os
import ssl
import stat
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest

INSTALL_SH = Path(__file__).resolve().parents[1] / "public" / "install.sh"
SERVER = "127.0.0.1"
SITE_KEY = "site-a-key-0123456789"
# from core/site_key.py of Lente, for SITE_KEY
DEPLOYMENT_KEY = bytes.fromhex(
    "64c415622c8d03603c4307329536a2ce41589b9c4fa77919d29319b2eb6dc507")
PRISM_SH = """#!/bin/bash
echo "prism.sh $*" >> "$CALLS"
[[ " $* " == *" $FAILS "* ]] && exit 1
if [[ $* == *enroll* ]]; then echo "server=127.0.0.1" > .prism_options; fi
exit 0
"""
OLD_DEMO_SETTINGS = '{"demo": true, "site_key": "demo-site-key-change-me"}'
FAKES = {
    "docker": """
[[ $1 == version && -n $DOCKER_REFUSES && -z $INSTALL_IN_DOCKER_GROUP ]] && exit 1
[[ $1 == ps ]] && { echo "$CONTAINERS"; exit 0; }
[[ $1 == logs ]] && echo "the log of $4"
exit 0""",
    "sudo": """echo "sudo $*" >> "$CALLS"
[[ $1 == hostnamectl ]] && echo "$3" > "$NAME_FILE"
[[ $* != *"apt-get install"* || -z $NO_INTERNET ]]""",
    "hostname": 'cat "$NAME_FILE"',
    "curl": 'echo "curl ${!#}" >> "$CALLS"; [[ ${!#} != "$NO_PAGE" && -z $NO_INTERNET ]]',
    "sg": 'echo "sg $1" >> "$CALLS"; exec bash -c "$3"',
    "uname": 'echo "${UNAME:-Linux}"',
}
CONTINUE, NAME, RESTART = "y", "line1-eol-01", "y"
NEW_STATION = (CONTINUE, SITE_KEY, NAME, RESTART)
PAGE = "http://127.0.0.1:6590/"


class FakeLente(ThreadingHTTPServer):
    def __init__(self):
        super().__init__((SERVER, 0), Handler)
        self.files = {"prism.sh": PRISM_SH.encode()}
        self.offered = {}    # name: SHA-256, instead of that of the file
        self.use_https = False
        self.nonce = None    # None: the one of the request
        self.busy = 0        # replies before the image is there
        threading.Thread(target=self.serve_forever, args=(0.01,), daemon=True).start()

    def reply(self, url):
        """:return: (status code, headers, body)"""
        name = url.path[1:]
        if name != "imageOffer":
            return (200, {}, self.files[name]) if name in self.files else (404, {}, b"")
        if self.busy:
            self.busy -= 1
            return 503, {"Retry-After": "0"}, b'{"problem": "Lente is getting the image"}'
        query = parse_qs(url.query)
        hashes = {name: hashlib.sha256(data).hexdigest() for name, data in self.files.items()}
        text = json.dumps({"nonce": self.nonce or query["nonce"][0], "product": query["product"][0],
                           "files": {**hashes, **self.offered}, "use_https": self.use_https})
        mac = hmac.new(DEPLOYMENT_KEY, text.encode(), hashlib.sha256).hexdigest()
        return 200, {}, json.dumps({"offer": text, "mac": mac}).encode()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        status, headers, body = self.server.reply(urlparse(self.path))
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


@pytest.fixture
def lente():
    server = FakeLente()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def https(lente, tmp_path):
    """Lente uses HTTPS -> its cert.pem"""
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2",
                    "-subj", "/CN=prism_lente", "-keyout", key, "-out", cert],
                   check=True, capture_output=True)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    lente.socket = context.wrap_socket(lente.socket, server_side=True)
    lente.files["cert.pem"] = cert.read_bytes()
    lente.use_https = True
    return cert.read_bytes()


@pytest.fixture
def computer(tmp_path, lente):
    """A new computer: run(*args, typed=...), and the state it leaves"""
    bin_dir, calls, name_file = tmp_path / "bin", tmp_path / "calls.log", tmp_path / "name"
    bin_dir.mkdir()
    for name, text in FAKES.items():
        (bin_dir / name).write_text(f"#!/bin/bash\n{text}\n")
        (bin_dir / name).chmod(0o755)
    name_file.write_text("ubuntu\n")
    (tmp_path / "os-release").write_text("ID=ubuntu\n")
    (tmp_path / "hosts").write_text("127.0.0.1 localhost\n")
    install_sh = tmp_path / "install.sh"
    install_sh.write_text(INSTALL_SH.read_text()
                          .replace("LENTE_PORT=6595", f"LENTE_PORT={lente.server_address[1]}")
                          .replace("PAGE_TIMEOUT_S=180", "PAGE_TIMEOUT_S=0")
                          .replace("=/etc/", f"={tmp_path}/"))
    public = tmp_path / "home" / "prism" / "public"

    def run(*args, typed=NEW_STATION, **env):
        calls.write_text("")
        env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "CALLS": str(calls),
               "HOME": str(tmp_path / "home"), "NAME_FILE": str(name_file),
               "FAILS": "none", **env}
        r = subprocess.run(["bash", install_sh, *(args or (SERVER,))], env=env, cwd=tmp_path,
                           input="".join(f"{line}\n" for line in typed), capture_output=True,
                           text=True, timeout=30)
        return SimpleNamespace(rc=r.returncode, out=r.stdout, err=r.stderr,
                               calls=calls.read_text().splitlines())

    return SimpleNamespace(run=run, public=public, name_file=name_file, folder=tmp_path,
                           settings=lambda: json.loads((public / "settings.json").read_text()))


def test_new_prism(computer):
    r = computer.run()
    assert r.rc == 0, r.err
    assert r.calls == [f"sudo hostnamectl set-hostname {NAME}",
                       f"prism.sh --server={SERVER} --pull enroll",
                       "prism.sh --restart=always start",
                       f"curl {PAGE}"]
    settings = computer.settings()
    # the others are set in Lente (a09-lente#150)
    assert settings == {"site_key": SITE_KEY, "use_https": False}
    assert stat.S_IMODE((computer.public / "settings.json").stat().st_mode) == 0o600
    assert f"'{NAME} Prism'" in r.out and "Sync Users" in r.out
    assert SITE_KEY not in r.out + r.err


def test_where_the_site_key_is(computer):
    """Told before it is asked for, and not when the computer has it already"""
    command = "grep -hs site_key ~/git/scripts/public/settings.json"
    assert command in computer.run().out
    assert command not in computer.run(typed=(CONTINUE, "n")).out


def test_https(computer, https):
    r = computer.run(f"https://{SERVER}")
    assert r.rc == 0, r.err
    assert (computer.public / "cert.pem").read_bytes() == https
    assert computer.settings()["use_https"] is True
    assert r.calls[-1] == "curl https://127.0.0.1:6590/"


def test_name_and_restart(computer):
    """The name is given, and Prism is not started with the computer"""
    r = computer.run("--name=eol-02", SERVER, typed=(CONTINUE, SITE_KEY, "n"))
    assert r.rc == 0, r.err
    assert "sudo hostnamectl set-hostname eol-02" in r.calls
    assert "prism.sh --restart=no start" in r.calls


def test_name_in_the_hosts_file(computer):
    """[Edge] Ubuntu lists the computer there, sudo looks it up"""
    (computer.folder / "hosts").write_text("127.0.0.1 localhost\n127.0.1.1 ubuntu\n")
    r = computer.run()
    assert [c for c in r.calls if c.startswith("sudo sed") and NAME in c]


def test_lente_gets_the_image_first(computer, lente):
    """[Edge] right after Lente was installed"""
    lente.busy = 2
    r = computer.run()
    assert r.rc == 0
    assert r.out.count("waiting...") == 1


# --- run again ---

def test_run_again(computer):
    """[Edge] keeps the settings, the name and the enrolment"""
    computer.run()
    settings = computer.public / "settings.json"
    settings.write_text('{\n  // mine\n  "site_key": "%s", "max_runners": 2,\n}' % SITE_KEY)
    options = computer.public / ".prism_options"
    options.write_text(f"server={SERVER}\nrestart=no\n")
    before = settings.read_text()
    r = computer.run(typed=(CONTINUE, "n"))
    assert r.rc == 0, r.err
    assert r.calls == ["prism.sh start", f"curl {PAGE}"]
    assert settings.read_text() == before


def test_run_again_after_a_wrong_code(computer):
    """[Unhappy] the code was refused, it continues from there"""
    r = computer.run(FAILS="enroll")
    assert r.rc == 1 and "Run this script again" in r.err
    assert not any("start" in call for call in r.calls)
    r = computer.run(typed=(CONTINUE, NAME, RESTART))
    assert r.rc == 0, r.err
    assert f"prism.sh --server={SERVER} --pull enroll" in r.calls


def test_enrol_again(computer):
    """[Edge] with a new code, Prism keeps the image that it has"""
    computer.run()
    r = computer.run(typed=(CONTINUE, "y", RESTART))
    assert r.rc == 0, r.err
    assert f"prism.sh --server={SERVER} enroll" in r.calls


def test_rename_after_installation(computer):
    """[Unhappy] Lente knows it by the old name"""
    computer.run()
    r = computer.run("--name=other", SERVER, typed=(CONTINUE,))
    assert r.rc == 1 and "already installed as line1-eol-01" in r.err
    assert r.calls == []


def test_prism_on_the_computer_of_lente(computer):
    """[Edge] Lente is there, so the name is not asked for"""
    r = computer.run(typed=(CONTINUE, SITE_KEY, RESTART), CONTAINERS="0123")
    assert r.rc == 0, r.err
    assert not any("hostnamectl" in call for call in r.calls)


# --- refused, and nothing is installed ---

def assert_not_installed(computer, r, text):
    assert r.rc == 1
    assert text in r.err, r.err
    assert not any(call.startswith(("prism.sh", "sudo")) for call in r.calls)
    assert not computer.public.exists() or not any(computer.public.iterdir())


@pytest.mark.parametrize("site_key, text", [("site-b-key-0123456789", "the one of Lente"),
                                            ("demo-site-key-change-me", "demo placeholder"),
                                            ("short", "at least 16")])
def test_wrong_site_key(computer, site_key, text):
    """[Unhappy]"""
    assert_not_installed(computer, computer.run(typed=(CONTINUE, site_key)), text)


def test_demo_site_key_in_the_settings(computer):
    """[Unhappy] see test_wrong_site_key, from an older version"""
    computer.public.mkdir(parents=True)
    settings = computer.public / "settings.json"
    settings.write_text(OLD_DEMO_SETTINGS)
    r = computer.run()
    assert r.rc == 1
    assert "demo placeholder" in r.err and "token_urlsafe" in r.err
    assert [p.name for p in computer.public.iterdir()] == ["settings.json"]
    assert settings.read_text() == OLD_DEMO_SETTINGS


def test_changed_prism_sh(computer, lente):
    """[Unhappy] somebody on the network changed it"""
    lente.offered["prism.sh"] = "0" * 64
    assert_not_installed(computer, computer.run(), "prism.sh is refused")


def test_changed_certificate(computer, lente, https):
    """[Unhappy]"""
    lente.offered["cert.pem"] = "0" * 64
    assert_not_installed(computer, computer.run(f"https://{SERVER}"), "cert.pem is refused")


def test_old_offer(computer, lente):
    """[Unhappy] recorded before, its MAC is right"""
    lente.nonce = "0" * 32
    assert_not_installed(computer, computer.run(), "not for this request")


def test_http_offer_of_a_lente_with_https(computer, lente):
    """[Unhappy] somebody on the network answers instead of Lente, to see the enrolment"""
    lente.use_https = True
    assert_not_installed(computer, computer.run(), f"https://{SERVER}")


def test_lente_not_reachable(computer, lente):
    """[Unhappy]"""
    lente.shutdown()
    lente.server_close()
    assert_not_installed(computer, computer.run(), "can't be reached")


def test_macos(computer):
    """[Edge] says what to do by hand"""
    r = computer.run(UNAME="Darwin")
    assert "Install Docker Desktop" in r.out
    assert_not_installed(computer, r, "")


def test_another_linux(computer):
    """[Edge]"""
    (computer.folder / "os-release").write_text("ID=debian\n")
    assert_not_installed(computer, computer.run(), "only for Ubuntu")


@pytest.mark.parametrize("args", [("lente.local",), ("192.168.0.300",), (SERVER, SERVER),
                                  ("--name=a b", SERVER), ("--name=x;reboot", SERVER),
                                  ("--bad", SERVER)])
def test_bad_command_line(computer, args):
    """[Unhappy]"""
    assert_not_installed(computer, computer.run(*args), "ERROR")


# --- Docker ---

def path_without_docker(computer):
    """A PATH with only the fakes, except docker, and the programs that are used"""
    (computer.folder / "bin" / "docker").unlink()
    tools = computer.folder / "tools"
    tools.mkdir()
    for name in ("bash", "sh", "cat", "grep", "id", "mktemp", "rm", "mkdir", "python3", "sed"):
        (tools / name).symlink_to(os.path.realpath(f"/usr/bin/{name}"))
    return f"{computer.folder / 'bin'}:{tools}"


def test_no_docker_and_no_internet(computer):
    """[Unhappy] Lente is not asked, as Docker is needed first"""
    r = computer.run(PATH=path_without_docker(computer), NO_INTERNET="1", typed=(CONTINUE,))
    assert_not_installed(computer, r, "Connect this computer to the internet")


def test_packages_and_no_internet(computer):
    """[Unhappy] refers to test_no_docker_and_no_internet, also Python is missing"""
    path = path_without_docker(computer)
    (computer.folder / "tools" / "python3").unlink()
    r = computer.run(PATH=path, NO_INTERNET="1", typed=(CONTINUE,))
    assert r.rc == 1 and "Connect this computer to the internet" in r.err
    assert r.calls[-1].endswith("apt-get install -y -q python3")
    assert not computer.public.exists()


def test_docker_is_installed(computer):
    """The installer of Docker is run, the fake one installs nothing"""
    r = computer.run(PATH=path_without_docker(computer), typed=(CONTINUE,))
    assert any(call.startswith("sudo sh ") for call in r.calls)


def test_account_can_not_use_docker_yet(computer):
    """[Edge] it goes on as a member of the group, without asking again"""
    r = computer.run(DOCKER_REFUSES="1")
    assert r.rc == 0, r.err
    assert "sg docker" in r.calls
    assert r.out.count("This installs Prism") == 1


def test_page_does_not_answer(computer):
    """[Unhappy] shows the log of Prism"""
    r = computer.run(NO_PAGE=PAGE)
    assert r.rc == 1
    assert "Prism does not answer" in r.err and "the log of prism" in r.out + r.err
