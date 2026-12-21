"""Tests for public/prism/drivers/rest/prism_rest_cli.py, against a local test server.

Run from the scripts repo root: python -m pytest tests
"""
import http.server
import json
import socket
import ssl
import subprocess
import threading

import pytest

from public.prism.drivers.rest import prism_rest_cli as cli

TOKEN = "0123456789abcdef"
RUN = "9f2c41d07ab3e658"
ACCEPTED = {"run": RUN, "target": "JIG1", "channel": 0}
RUNNING = {**ACCEPTED, "state": "RUNNING", "result": None}
DONE_PASS = {**ACCEPTED, "state": "DONE", "result": "PASS"}
DONE_FAIL = {**ACCEPTED, "state": "DONE", "result": "FAIL"}
PLAY = ["play", "-t", "JIG1"]


class Handler(http.server.BaseHTTPRequestHandler):
    """Sends server.replies in order, the last one again and again"""

    def _reply(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.server.requests.append((self.command, self.path, json.loads(body or "null"),
                                     self.headers["Authorization"]))
        replies = self.server.replies
        code, reply = replies.pop(0) if len(replies) > 1 else replies[0]
        if code is None:  # the connection is lost
            return
        self.send_response(code)
        self.end_headers()
        self.wfile.write(reply if isinstance(reply, bytes) else json.dumps(reply).encode())

    do_GET = do_POST = _reply

    def log_message(self, *args):
        pass


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setenv(cli.TOKEN_ENV, TOKEN)
    monkeypatch.setattr(cli, "POLL_SEC", 0.01)
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    s.requests, s.replies = [], []
    s.handle_error = lambda *args: None  # a client that refuses the certificate
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()
    s.server_close()


def run_cli(server, *args, scheme="http"):
    url = "{}://127.0.0.1:{}".format(scheme, server.server_port)
    return cli.main(["--url", url, *args])


def printed(capsys):
    return [json.loads(line) for line in capsys.readouterr().out.splitlines()]


@pytest.mark.parametrize("done, code", [
    (DONE_PASS, 0),
    (DONE_FAIL, 1),                                # [Unhappy]
    ({**DONE_PASS, "result": "INTERNAL_ERROR"}, 1),  # [Unhappy] the script crashed
])
def test_play_waits_for_the_result(server, capsys, done, code):
    server.replies = [(202, ACCEPTED), (200, RUNNING), (200, done)]
    assert run_cli(server, *PLAY, "-c", "0", "--data", '{"fw": "é"}') == code
    assert printed(capsys) == [ACCEPTED, done]
    auth = "Bearer " + TOKEN
    assert server.requests == [
        ("POST", "/api/v1/play", {"target": "JIG1", "channel": 0, "data": {"fw": "é"}}, auth),
        ("GET", "/api/v1/runs/" + RUN, None, auth), ("GET", "/api/v1/runs/" + RUN, None, auth)]


def test_play_no_wait(server, capsys):
    """[Edge] a field that is not given is not sent"""
    server.replies = [(202, ACCEPTED)]
    assert run_cli(server, *PLAY, "--no-wait") == 0
    assert printed(capsys) == [ACCEPTED]
    assert [r[2] for r in server.requests] == [{"target": "JIG1"}]


def test_play_survives_a_lost_connection(server):
    """[Edge] one poll fails"""
    server.replies = [(202, ACCEPTED), (None, None), (200, DONE_PASS)]
    assert run_cli(server, *PLAY) == 0


def test_play_timeout(server, capsys):
    """[Unhappy] the error has the run ID, so the client can poll it later"""
    server.replies = [(202, ACCEPTED), (200, RUNNING)]
    assert run_cli(server, *PLAY, "--timeout", "0.1") == 2
    assert RUN in capsys.readouterr().err


@pytest.mark.parametrize("code, reply, error", [
    (409, {"error": "channel 0 is busy"}, "HTTP 409: channel 0 is busy"),
    (502, b"<html>", "is this Prism?"),
])
def test_refused(server, capsys, code, reply, error):
    """[Unhappy]"""
    server.replies = [(code, reply)]
    assert run_cli(server, *PLAY) == 2
    assert error in capsys.readouterr().err


def test_message_from_a_file(server, tmp_path):
    data = tmp_path / "data.json"
    data.write_text('{"vdd_mv": 3300}')
    server.replies = [(202, {"queued": 1, "dropped": 0})]
    assert run_cli(server, "message", "-r", RUN, "-i", "TST020", "--data", f"@{data}") == 0
    assert server.requests[0][:3] == (
        "POST", "/api/v1/message", {"run": RUN, "item": "TST020", "data": {"vdd_mv": 3300}})


@pytest.mark.parametrize("args, path", [
    (["status"], "/api/v1/targets"),
    (["status", "-r", RUN], "/api/v1/runs/" + RUN),
    (["status", "-r", "../x"], "/api/v1/runs/..%2Fx"),  # [Edge]
])
def test_status(server, args, path):
    server.replies = [(200, {})]
    assert run_cli(server, *args) == 0
    assert server.requests[0][:2] == ("GET", path)


@pytest.mark.parametrize("args", [
    [*PLAY, "--data", "{nope"],
    [*PLAY, "--data", "@/no/such/file"],
    ["--url", "prism:6590", *PLAY],
    ["--cert", "cert.pem", *PLAY],
])
def test_bad_arguments(server, args):
    """[Unhappy] nothing is sent"""
    assert run_cli(server, *args) == 2
    assert server.requests == []


def test_no_token(server, monkeypatch, capsys):
    """[Unhappy]"""
    monkeypatch.delenv(cli.TOKEN_ENV)
    assert run_cli(server, *PLAY) == 2
    assert cli.TOKEN_ENV in capsys.readouterr().err


def test_prism_not_reached(monkeypatch):
    """[Unhappy]"""
    monkeypatch.setenv(cli.TOKEN_ENV, TOKEN)
    with socket.socket() as s:  # bound, not listening
        s.bind(("127.0.0.1", 0))
        assert cli.main(["--url", "http://127.0.0.1:{}".format(s.getsockname()[1]), *PLAY]) == 2


# ---- use_https -------------------------------------------------------------------------------

def make_cert(folder, name):
    cert, key = str(folder / (name + ".pem")), str(folder / (name + ".key"))
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-out", cert,
                    "-keyout", key, "-days", "2", "-subj", "/CN=site"],
                   check=True, capture_output=True)
    return cert, key


@pytest.fixture
def https_server(server, tmp_path):
    server.cert, key = make_cert(tmp_path, "site")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(server.cert, key)
    server.socket = context.wrap_socket(server.socket, server_side=True,
                                        do_handshake_on_connect=False)
    server.replies = [(200, {"targets": []})]
    return server


def test_https_with_the_site_cert(https_server):
    assert run_cli(https_server, "--cert", https_server.cert, "status", scheme="https") == 0


def test_https_with_another_cert(https_server, tmp_path, capsys):
    """[Unhappy] the token is not sent to a server with another certificate"""
    other, _ = make_cert(tmp_path, "other")
    assert run_cli(https_server, "--cert", other, "status", scheme="https") == 2
    assert "certificate" in capsys.readouterr().err
    assert run_cli(https_server, "status", scheme="https") == 2  # no --cert, self-signed
    assert https_server.requests == []
