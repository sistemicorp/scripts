"""public/proxy/proxy.sh setup, with a fake docker that records its command lines, and the
server checks of check_exposed.sh."""
import os
import shutil
import socket
import ssl
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

PROXY = Path(__file__).resolve().parents[1] / "public" / "proxy"
DOMAIN = "lente.example.com"
LAN_IP = "192.168.0.10"
# the questions of setup, in order; the email is not asked with --test
QUESTIONS = ["LENTE_DOMAIN", "LETSENCRYPT_EMAIL", "CORS_ORIGINS", "LENTE_LAN_IP", "CDN_RANGES",
             "CDN_IP_HEADER", "LENTE_IMAGE"]
# keeps Git Bash on Windows from changing the /CN= of openssl
OPENSSL_ENV = {**os.environ, "MSYS_NO_PATHCONV": "1"}

needs_openssl = pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")


def make_script(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)
    return path


class Setup:
    """ proxy.sh setup in a scratch public folder """

    def __init__(self, tmp_path):
        self.dir = tmp_path / "public" / "proxy"
        self.script = make_script(self.dir / "proxy.sh", (PROXY / "proxy.sh").read_text())
        (self.dir.parent / "cert.pem").touch()  # setup makes the site certificate if missing
        self.live = self.dir / "letsencrypt" / "live" / DOMAIN
        self.log = tmp_path / "docker.log"
        # bash reads this file before the script; "python -c" is the look for the certificate
        # as root
        fakes = tmp_path / "fakes.sh"
        fakes.write_text(f'docker () {{ echo "$*" >> "{self.log.as_posix()}"\n'
                         '            [[ "$*" != *" -c "* ]] || return $ROOT_LOOK\n'
                         '            [[ "$*" != *certonly* ]] || return $CERTBOT_RC; }\n'
                         'hostname () { echo "$HOST_IPS "; }\n')
        self.env = {**OPENSSL_ENV, "BASH_ENV": fakes.as_posix()}

    def run(self, *flags, root_sees_cert=False, host_ips=f"{LAN_IP} 172.17.0.1", certbot_rc=0,
            **answers):
        """ (output, .env values, docker command lines); Enter where there is no answer """
        self.log.write_text("")
        questions = [q for q in QUESTIONS if not (flags and q == "LETSENCRYPT_EMAIL")]
        env = {**self.env, "HOST_IPS": host_ips, "ROOT_LOOK": "0" if root_sees_cert else "1",
               "CERTBOT_RC": str(certbot_rc)}
        typed = "".join(answers.get(q, "") + "\n" for q in questions)
        r = subprocess.run([self.script, "setup", *flags], env=env, input=typed.encode(),
                           capture_output=True, timeout=60)
        assert r.returncode == certbot_rc, r.stdout + r.stderr
        lines = [x.split("=", 1) for x in (self.dir / ".env").read_text().splitlines() if "=" in x]
        return r.stdout.decode(), {key: value.strip('"') for key, value in lines}, \
            self.log.read_text().splitlines()


@pytest.fixture
def setup(tmp_path):
    return Setup(tmp_path)


def certbot_calls(calls):
    return [c for c in calls if "certonly" in c]


def make_cert(folder, *args):
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", *args],
                   cwd=folder, env=OPENSSL_ENV, check=True, capture_output=True)


@needs_openssl
def test_setup_after_test_mode_gets_a_real_certificate(setup):
    """The self-signed certificate of --test is not kept for production"""
    setup.run("--test")
    assert (setup.live / "fullchain.pem").exists()
    _out, env, calls = setup.run()
    assert env["PROXY_TEST"] == "0"
    assert not setup.live.exists()
    assert f"-d {DOMAIN}" in certbot_calls(calls)[0]


@needs_openssl
def test_test_certificate_is_kept_when_certbot_fails(setup):
    """[Unhappy] a site that runs on the test certificate still starts, port 80 is in use when
    setup is run without ./proxy.sh stop"""
    setup.run("--test")
    before = (setup.live / "fullchain.pem").read_bytes()
    for _ in range(2):
        setup.run(certbot_rc=125)
        assert (setup.live / "fullchain.pem").read_bytes() == before
    setup.run()
    assert not setup.live.exists()
    assert not (setup.dir / "letsencrypt" / "test_cert").exists()


@needs_openssl
def test_test_mode_keeps_its_certificate(setup):
    setup.run("--test")
    before = (setup.live / "fullchain.pem").read_bytes()
    out, _env, _calls = setup.run("--test")
    assert f"Certificate for {DOMAIN} found" in out
    assert (setup.live / "fullchain.pem").read_bytes() == before


@needs_openssl
@pytest.mark.parametrize("flags", [[], ["--test"]])
def test_real_certificate_is_never_removed(setup, flags):
    setup.live.mkdir(parents=True)
    make_cert(setup.live, "-subj", "/CN=ca", "-out", "ca.pem", "-keyout", "ca.key")
    make_cert(setup.live, "-subj", f"/CN={DOMAIN}", "-CA", "ca.pem", "-CAkey", "ca.key",
              "-out", "fullchain.pem", "-keyout", "privkey.pem")
    out, _env, calls = setup.run(*flags)
    assert f"Certificate for {DOMAIN} found" in out
    assert (setup.live / "fullchain.pem").exists()
    assert not certbot_calls(calls)


def test_damaged_certificate_is_kept(setup):
    """[Edge] openssl can't tell whose it is"""
    setup.live.mkdir(parents=True)
    (setup.live / "fullchain.pem").write_text("junk")
    setup.run()
    assert (setup.live / "fullchain.pem").exists()


@pytest.mark.parametrize("flags", [[], ["--test"]])
def test_certificate_that_only_root_can_see(setup, flags):
    """[Edge] certbot makes its folders for root only, and setup is run again to change a setting"""
    setup.live.parent.mkdir(parents=True)
    out, _env, calls = setup.run(*flags, root_sees_cert=True)
    assert f"Certificate for {DOMAIN} found" in out
    assert not certbot_calls(calls)
    look = [c for c in calls if " -c " in c]
    assert len(look) == 1 and "--user 0 " in look[0]
    assert look[0].endswith(f" letsencrypt/live/{DOMAIN}/fullchain.pem")


def test_first_setup_does_not_let_docker_make_the_folder(setup):
    """[Edge] docker -v would make letsencrypt/ for root, then --test can't write there"""
    _out, _env, calls = setup.run()
    assert not [c for c in calls if " -c " in c]
    assert certbot_calls(calls)


def test_domain_is_lowercased(setup):
    """certbot stores the certificate under the lowercase name"""
    _out, env, _calls = setup.run(LENTE_DOMAIN="Lente.Example.COM")
    assert env["LENTE_DOMAIN"] == DOMAIN


def test_cdn_ranges_can_be_cleared(setup):
    assert setup.run()[1]["CDN_RANGES"] == ""
    assert setup.run(CDN_RANGES="203.0.113.0/24")[1]["CDN_RANGES"] == "203.0.113.0/24"
    assert setup.run()[1]["CDN_RANGES"] == "203.0.113.0/24"
    assert setup.run(CDN_RANGES="none")[1]["CDN_RANGES"] == ""


@pytest.mark.parametrize("host_ips, default", [
    ("192.168.0.10 8.8.8.8", "192.168.0.10"),
    ("172.31.0.2", "172.31.0.2"),
    ("100.127.0.2", "100.127.0.2"),
    ("8.8.8.8 172.17.0.1", ""),  # the docker bridge is no LAN address either
    ("172.32.0.1", ""),
    ("100.128.0.1", ""),
    ("", ""),
])
def test_lan_ip_default_is_never_public(setup, host_ips, default):
    assert setup.run(host_ips=host_ips)[1]["LENTE_LAN_IP"] == default


# --- check_exposed.sh

def has_ipv6():
    try:
        with socket.socket(socket.AF_INET6) as s:
            s.bind(("::1", 0))
        return True
    except OSError:
        return False


needs_curl = pytest.mark.skipif(not shutil.which("curl"), reason="needs curl")
needs_ipv6 = pytest.mark.skipif(not has_ipv6(), reason="needs IPv6")


def check_server(tmp_path, server, *flags, ports="", https_port=443):
    """ (exit code, output) of the --server checks """
    # bash reads this file before the script; macOS has no timeout command
    fakes = tmp_path / "fakes.sh"
    fakes.write_text('timeout () { return 127; }\n'
                     'curl () { case "$*" in\n'
                     '            */station/enroll) echo 429 ;;  # as the proxy should\n'
                     '            *//typo.invalid*) echo 000; return 6 ;;  # no such name\n'
                     '            *) command curl "$@" ;;\n'
                     '          esac; }\n')
    text = (PROXY / "check_exposed.sh").read_text()
    for old, new in (("TIMEOUT_S=10", "TIMEOUT_S=3"),
                     # without the checks of the url, they take long
                     ("expect () {\n", "expect () {\n  return\n"),
                     ('PRIVATE_PORTS="6595 5432"', f'PRIVATE_PORTS="{ports}"'),
                     (":443:$server:443", f":443:$server:{https_port}")):
        assert old in text
        text = text.replace(old, new)
    script = make_script(tmp_path / "check_exposed.sh", text)
    r = subprocess.run([script, "--server", server, *flags, "https://lente.invalid",
                        "https://app1.example.com"],
                       env={**os.environ, "BASH_ENV": fakes.as_posix()},
                       capture_output=True, text=True, timeout=60)
    return r.returncode, r.stdout


@needs_curl
@pytest.mark.parametrize("server, address", [
    ("127.0.0.1", "127.0.0.1"),
    pytest.param("::1", "::1", marks=needs_ipv6),
    pytest.param("[::1]", "::1", marks=needs_ipv6),
])
def test_open_port_fails(tmp_path, server, address):
    """[Edge] without the timeout command, and with an IPv6 address"""
    family = socket.AF_INET6 if ":" in address else socket.AF_INET
    with socket.socket(family) as listener, socket.socket(family) as closed:
        for s in (listener, closed):
            s.bind((address, 0))
        listener.listen()  # connects, but never replies
        is_open, is_closed = (s.getsockname()[1] for s in (listener, closed))
        rc, out = check_server(tmp_path, server, ports=f"{is_open} {is_closed}")
    assert f"FAIL  port {is_open} closed: it is open" in out
    assert f"PASS  port {is_closed} closed" in out
    assert (rc, out.count("FAIL  ")) == (1, 1)


@needs_curl
@pytest.mark.parametrize("server", ["typo.invalid", "127.0.0.1:443", "https://127.0.0.1"])
def test_server_that_is_no_address_fails(tmp_path, server):
    """[Unhappy] nothing was checked, so it must not pass"""
    rc, out = check_server(tmp_path, server, ports="6595")
    assert "FAIL  port 6595 closed: not checked" in out
    assert rc == 1


@needs_curl
@needs_openssl
@pytest.mark.parametrize("server", ["127.0.0.1", "localhost"])
def test_answer_without_the_cdn_fails(tmp_path, server):
    """[Edge] with the name of the server too"""
    make_cert(tmp_path, "-subj", f"/CN={DOMAIN}", "-out", "cert.pem", "-keyout", "key.pem")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(tmp_path / "cert.pem", tmp_path / "key.pem")
    with HTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler) as httpd:  # answers 501
        httpd.socket = context.wrap_socket(httpd.socket, server_side=True)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        rc, out = check_server(tmp_path, server, "--cdn-only", https_port=httpd.server_port)
        httpd.shutdown()
    assert "FAIL  only through the CDN: the server answered 501 directly" in out
    assert (rc, out.count("FAIL  ")) == (1, 1)
