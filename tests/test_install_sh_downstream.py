"""install.sh --lente <address> installs a Lente with another above it (sistemicorp/a09-lente#132).

FakeUpstream has the enrolment, the library and the files of the image.  As in test_install_sh.py
the commands only write what they are asked to do to calls.log, but "docker pull" gets the files of
the image, from the address that install.sh gives it.
"""
import base64
import hashlib
import hmac
import json
import os
import ssl
import stat
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest
from test_install_sh import DEPLOYMENT_KEY, FAKES, INSTALL_SH, SITE_KEY

SERVER, NAME, COMPUTER = "127.0.0.1", "factory-2", "factory-2 Lente"
CODE, SECRET = "ABCD-1234", "secret-of-this-lente"
EMAIL, PASSWORD = "me@example.com", "a-long-password"
LAYER = b"a layer" * 100_000
MANIFEST = json.dumps({"mediaType": "application/vnd.oci.image.manifest.v1+json"}).encode()


def digest_of(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


PULL = f"""
import socket, sys, urllib.request
address, image = sys.argv[1].split("/", 1)
name, digest = image.split("@")
with socket.create_connection(address.split(":"), timeout=5) as s:
    s.sendall(bytes([22, 3, 1, 0, 100, 1]))  # Docker tries HTTPS first
    assert s.recv(5) == b"HTTP/"
head = urllib.request.Request(f"http://{{address}}/v2/{{name}}/manifests/{{digest}}", method="HEAD")
assert urllib.request.urlopen(head).headers["Docker-Content-Digest"] == digest
url = f"http://{{address}}/v2/"
urllib.request.urlopen(url)
manifest = urllib.request.urlopen(f"{{url}}{{name}}/manifests/{{digest}}")
print("pulled", manifest.headers["Content-Type"])
layer = urllib.request.Request(f"{{url}}{{name}}/blobs/{digest_of(LAYER)}",
                               headers={{"Range": "bytes=7-"}})
r = urllib.request.urlopen(layer)
print("layer", r.status, len(r.read()))
"""
LENTE_SH = "#!/bin/bash\necho \"lente.sh $*\" >> $CALLS\necho restart=always > .lente_options\n"
DOWNSTREAM_FAKES = {
    **FAKES,
    # "docker run" of core.scripts_fetch makes the scripts
    "docker": """
[[ $1 == version || $1 == ps || $1 == logs ]] && exit 0
[[ "$1 $2" == "image inspect" ]] && { [[ -e $STATE/image && $3 == */lente ]]; exit; }
echo "docker $*" >> "$CALLS"
if [[ $1 == pull && $2 == 127.0.0.1:* ]]; then "$PYTHON" "$PULL" "$2" >> "$CALLS" || exit 1; fi
[[ $1 == tag ]] && touch "$STATE/image"
[[ $* == *add_admin* ]] && cat > /dev/null
if [[ $* == *scripts_fetch* ]]; then
    [[ -n $NO_SCRIPTS ]] && exit 1
    mkdir -p prism && touch prism/api.py && cp "$STATE/lente.sh" "$OPENSSL_CNF" .
fi
exit 0""",
}
INPUT = ("y", NAME, CODE, SITE_KEY, "y", "y", EMAIL, PASSWORD, PASSWORD, "y")


class FakeUpstream(ThreadingHTTPServer):
    def __init__(self):
        super().__init__((SERVER, 0), Handler)
        self.library = {
            "number": 1, "released": {"Prism": "0.9.7", "Lente": "0.9.8"}, "previous": {},
            "images": {"Lente": [{"version": "0.9.8", "digest": digest_of(MANIFEST),
                                  "size": 1000}]}}
        self.files = {digest_of(data): data for data in (MANIFEST, LAYER)}
        self.busy = 0
        self.enrolled = []
        threading.Thread(target=self.serve_forever, args=(0.01,), daemon=True).start()

    def enroll(self, body):
        request = json.loads(body)
        self.enrolled.append(request["computer"])
        if request != {"computer": COMPUTER, "code": CODE}:
            return 403, {}, b'{"success": false}'
        return 200, {}, json.dumps({"success": True, "secret": SECRET}).encode()

    def reply(self, url, headers):
        """:return: (status code, headers, body)"""
        credential = base64.b64encode(f"{COMPUTER}:{SECRET}".encode()).decode()
        if headers["Authorization"] != f"Basic {credential}":
            return 403, {}, b""
        query = {name: values[0] for name, values in parse_qs(url.query).items()}
        if url.path == "/serverImages" and query["product"] == "Lente":
            data = self.files[query["digest"]]
            if not headers["Range"]:
                return 200, {}, data
            start = int(headers["Range"].removeprefix("bytes=").removesuffix("-"))
            content_range = f"bytes {start}-{len(data) - 1}/{len(data)}"
            return 206, {"Content-Range": content_range}, data[start:]
        if self.busy:
            self.busy -= 1
            return 503, {"Retry-After": "0"}, b'{"problem": "Lente is getting the image"}'
        text = json.dumps({"nonce": query["nonce"], **self.library})
        mac = hmac.new(DEPLOYMENT_KEY, text.encode(), hashlib.sha256).hexdigest()
        return 200, {}, json.dumps({"deployment": text, "mac": mac}).encode()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self._send(*self.server.reply(urlparse(self.path), self.headers))

    def do_POST(self):
        self._send(*self.server.enroll(self.rfile.read(int(self.headers["Content-Length"]))))

    def _send(self, status, headers, body):
        self.send_response(status)
        for name, value in {**headers, "Content-Length": str(len(body))}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


@pytest.fixture
def upstream():
    server = FakeUpstream()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def computer(tmp_path, upstream):
    """A new computer: run(typed, address), and the state it leaves"""
    bin_dir, calls, state = tmp_path / "bin", tmp_path / "calls.log", tmp_path / "state"
    name_file = tmp_path / "name"
    bin_dir.mkdir()
    state.mkdir()
    for name, text in DOWNSTREAM_FAKES.items():
        (bin_dir / name).write_text(f"#!/bin/bash\n{text}\n")
        (bin_dir / name).chmod(0o755)
    (state / "lente.sh").write_text(LENTE_SH)
    (state / "lente.sh").chmod(0o755)
    (state / "pull.py").write_text(PULL)
    name_file.write_text("ubuntu\n")
    (tmp_path / "os-release").write_text("ID=ubuntu\n")
    (tmp_path / "hosts").write_text("127.0.0.1 localhost\n")
    install_sh = tmp_path / "install.sh"
    install_sh.write_text(INSTALL_SH.read_text()
                          .replace("LENTE_PORT=6595", f"LENTE_PORT={upstream.server_address[1]}")
                          .replace("PAGE_TIMEOUT_S=180", "PAGE_TIMEOUT_S=0")
                          .replace("rsa:4096", "rsa:2048")  # faster
                          .replace("=/etc/os", f"={tmp_path}/os")
                          .replace("=/etc/hosts", f"={tmp_path}/hosts"))
    public = tmp_path / "home" / "lente" / "public"

    def run(typed=INPUT, address=SERVER, **env):
        calls.write_text("")
        env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "CALLS": str(calls),
               "HOME": str(tmp_path / "home"), "NAME_FILE": str(name_file), "STATE": str(state),
               "PYTHON": sys.executable, "PULL": str(state / "pull.py"),
               "OPENSSL_CNF": str(INSTALL_SH.parent / "openssl_req.cnf"), **env}
        r = subprocess.run(["bash", install_sh, "--lente", address], env=env, cwd=tmp_path,
                           input="".join(f"{line}\n" for line in typed), capture_output=True,
                           text=True, timeout=60)
        return SimpleNamespace(rc=r.returncode, out=r.stdout, err=r.stderr,
                               calls=calls.read_text().splitlines())

    return SimpleNamespace(run=run, public=public,
                           settings=lambda: json.loads((public / "settings.json").read_text()))


def test_downstream_lente(computer, upstream):
    r = computer.run()
    assert r.rc == 0, r.err
    settings = computer.settings()
    assert settings["result_server_url"] == f"http://{SERVER}:{upstream.server_address[1]}"
    assert (settings["site_key"], settings["root_authority"], settings["demo"]) == (
        SITE_KEY, False, False)
    assert f"UPSTREAM_LENTE_SECRET='{SECRET}'\n" in (computer.public / ".env").read_text()
    for name in ("settings.json", ".env", "key.pem"):
        assert stat.S_IMODE((computer.public / name).stat().st_mode) == 0o600
    assert "lente.sh --restart=always start" in r.calls
    assert "follow the 'Setup' panel" in r.out
    assert not any("git" in call.split()[0] for call in r.calls)


def test_image_is_from_the_lente_above(computer):
    r = computer.run()
    pulls = [call.split()[-1] for call in r.calls if call.startswith("docker pull")]
    assert pulls[0].startswith("127.0.0.1:")
    assert pulls[0].endswith(f"/sistemicorp/lente@{digest_of(MANIFEST)}")
    assert pulls[1:] == ["postgres:16"]
    assert "pulled application/vnd.oci.image.manifest.v1+json" in r.calls
    assert f"layer 206 {len(LAYER) - 7}" in r.calls  # [Edge] Docker continues a download
    assert f"docker tag {pulls[0]} sistemicorp/lente" in r.calls


def test_secrets_are_not_shown(computer):
    """Not on the screen, and not in the arguments of a command, which all users can see"""
    r = computer.run()
    for secret in (SITE_KEY, SECRET, PASSWORD,
                   computer.settings()["postgres"]["resultbasekeysv1"]["pw"]):
        assert secret not in r.out + r.err + "".join(r.calls)


def test_lente_above_gets_the_image_first(computer, upstream):
    """[Edge]"""
    upstream.busy = 2
    r = computer.run()
    assert r.rc == 0 and r.out.count("waiting...") == 1


def test_wrong_code(computer):
    """[Unhappy] nothing is saved, a new code continues"""
    r = computer.run(("y", NAME, "WRONG"))
    assert r.rc == 1 and COMPUTER in r.err
    assert list(computer.public.iterdir()) == []
    assert computer.run().rc == 0


def test_wrong_site_key(computer, upstream):
    """[Unhappy] the enrolment is kept, only the site_key is asked again"""
    r = computer.run((*INPUT[:3], "another-site-key-0123", "y"))
    assert r.rc == 1 and "check that the site_key" in r.err
    assert not (computer.public / "settings.json").exists()
    r = computer.run(("y", NAME, "n", *INPUT[3:]))
    assert r.rc == 0, r.err
    assert upstream.enrolled == [COMPUTER]


def test_scripts_not_downloaded(computer):
    """[Unhappy] Lente is not started, and running it again continues.  It asks for the image
    again, the one on the computer can be an old one"""
    r = computer.run(NO_SCRIPTS="1")
    assert r.rc == 1 and "scripts could not be downloaded" in r.err
    assert not any(call.startswith("lente.sh") for call in r.calls)
    r = computer.run(("y", NAME, "n", *INPUT[5:]))
    assert r.rc == 0, r.err
    assert any(call.startswith("docker pull 127") for call in r.calls)


def test_run_again(computer):
    """[Edge] keeps the image and the settings"""
    computer.run()
    before = computer.settings()
    r = computer.run(("y", "n", "n"))
    assert r.rc == 0, r.err
    assert computer.settings() == before
    assert not any(call.startswith("docker pull 127") for call in r.calls)


def test_layer_is_missing(computer, upstream):
    """[Unhappy] a file that is not there fails the download"""
    del upstream.files[digest_of(LAYER)]
    r = computer.run()
    assert r.rc == 1 and "could not be downloaded from the Lente above" in r.err


@pytest.fixture
def https(upstream, tmp_path):
    """The Lente above has HTTPS with a certificate for localhost -> (its url, its certificate)"""
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2",
                    "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
                    "-keyout", key, "-out", cert], check=True, capture_output=True)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    upstream.socket = context.wrap_socket(upstream.socket, server_side=True)
    return f"https://localhost:{upstream.server_address[1]}", cert


def test_https_as_behind_the_proxy(computer, https):
    """The certificate is accepted, as that of a real proxy is"""
    url, cert = https
    r = computer.run(address=url, SSL_CERT_FILE=str(cert))
    assert r.rc == 0, r.err
    assert computer.settings()["result_server_url"] == url


def test_https_needs_a_known_certificate(computer, upstream, https):
    """[Unhappy] a Lente with its own certificate, not behind the proxy, gets no code"""
    r = computer.run(address=https[0])
    assert r.rc == 1 and "must be behind the proxy" in r.err
    assert upstream.enrolled == []


@pytest.mark.parametrize("address", ["lente.example.com", "http://lente.example.com",
                                     "https://lente.example.com/x", "192.168.0.300"])
def test_address_is_not_valid(computer, address):
    """[Unhappy]"""
    r = computer.run(address=address)
    assert r.rc == 1 and "is not an IP address, or https:// and a name" in r.err
    assert r.calls == []
