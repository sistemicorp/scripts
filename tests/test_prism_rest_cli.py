"""Tests for public/prism/drivers/rest/prism_rest_cli.py, against a local test server.

Run from the scripts repo root: python -m pytest tests
"""
import http.server
import json
import os
import signal
import socket
import ssl
import subprocess
import sys
import threading
import time

import pytest

from public.prism.drivers.rest import prism_rest_cli as cli

TOKEN = "0123456789abcdef"
RUN = "9f2c41d07ab3e658"
ACCEPTED = {"run": RUN, "target": "JIG1", "channel": 0}
RUNNING = {**ACCEPTED, "state": "RUNNING", "result": None}
DONE_PASS = {**ACCEPTED, "state": "DONE", "result": "PASS"}
DONE_FAIL = {**ACCEPTED, "state": "DONE", "result": "FAIL"}
PLAY = ["play", "-t", "JIG1"]
SCRIPT = "public/prism/scripts/P1/P1_CI.scr"
LOAD = ["run", "--script", SCRIPT]
LOADED = {"run": RUN, "script": SCRIPT, "channel": 0}
STOP = ("POST", "/api/v1/runs/" + RUN + "/stop")
BUSY = {**ACCEPTED, "state": "NOT_RUN", "result": None, "error": "hardware is in use",
        "retry": True}
FAILED = {**DONE_FAIL, "ruid": "ruid-1", "script_result": {"note": "a|b"}, "failed_items": [
    {"item": "TST100_voltage", "result": "FAIL", "fail_msg": {"fid": "TST100-0", "msg": "a|<b>"},
     "measurements": [{"name": "P1.P1_CI.TST100_voltage.V3V3", "result": "FAIL", "value": "2.9",
                       "unit": "Volts", "min": "3.2", "max": "3.4"}]},
    {"item": "TST200_radio", "result": "TIMEOUT", "fail_msg": {}, "measurements": []}]}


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
    assert server.requests[-1][:2] == STOP


def test_run_loads_the_script(server, capsys):
    server.replies = [(202, LOADED), (200, RUNNING), (200, DONE_PASS)]
    assert run_cli(server, *LOAD, "--sub", "Loc=a=b", "--data", "[1]", "--operator", "ci") == 0
    assert printed(capsys) == [LOADED, {**DONE_PASS, "script": SCRIPT}]
    assert server.requests[0][:3] == ("POST", "/api/v1/load", {
        "script": SCRIPT, "subs": {"Loc": "a=b"}, "data": [1], "operator": "ci",
        "lost_after": cli.LOST_AFTER_SEC})


def test_failed_items_and_summary(server, capsys, tmp_path):
    """[Unhappy]"""
    summary = tmp_path / "summary.md"
    summary.write_text("before\n")
    server.replies = [(202, LOADED), (200, FAILED)]
    assert run_cli(server, *LOAD, "--summary", str(summary)) == 1
    err = capsys.readouterr().err
    assert "failed: TST100_voltage, FAIL, a|<b>, V3V3, 2.9 Volts, 3.2 to 3.4" in err
    assert "failed: TST200_radio, TIMEOUT" in err
    text = summary.read_text()
    assert text.startswith("before\n## Prism: FAIL\n")
    assert "| TST100_voltage | FAIL | a\\|&lt;b> | V3V3 | 2.9 Volts | 3.2 to 3.4 |" in text
    assert '      "note": "a|b"' in text


@pytest.mark.parametrize("low, high, text", [
    (None, None, ""), ("1", None, ">= 1"), (None, "2", "<= 2"), ("1", "2", "1 to 2")])
def test_limits(low, high, text):
    """[Edge] a measurement can have one limit or none"""
    assert cli.limits({"min": low, "max": high}) == text


@pytest.mark.parametrize("busy", [
    [(409, {"error": "the most scripts are loaded already"})], [(202, LOADED), (200, BUSY)]])
def test_wait_tries_again(server, monkeypatch, busy):
    monkeypatch.setattr(cli, "RETRY_SEC", 0.01)
    server.replies = [*busy, (202, LOADED), (200, DONE_PASS)]
    assert run_cli(server, *LOAD, "--wait", "5") == 0


@pytest.mark.parametrize("replies, args, loads", [
    ([(202, LOADED), (200, BUSY)], [], 1),
    ([(409, {"error": "busy"})], [], 1),
    ([(202, LOADED), (200, {**BUSY, "retry": False})], ["--wait", "5"], 1),
    ([(422, {"error": "sub Loc is missing"})], ["--wait", "5"], 1),
])
def test_does_not_try_again(server, replies, args, loads):
    """[Unhappy] without --wait, or when it can't help"""
    server.replies = replies
    assert run_cli(server, *LOAD, *args) == 2
    assert [r[1] for r in server.requests].count("/api/v1/load") == loads


@pytest.mark.parametrize("sig", [signal.SIGINT, signal.SIGTERM])
def test_cancelled_client_stops_the_test(server, sig):
    """[Unhappy] as GitHub does when a job is cancelled"""
    server.replies = [(202, LOADED), (200, RUNNING)]
    url = "http://127.0.0.1:{}".format(server.server_port)
    client = subprocess.Popen([sys.executable, cli.__file__, "--url", url, *LOAD],
                              env={**os.environ, cli.TOKEN_ENV: TOKEN},
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    deadline = time.monotonic() + 10
    while len(server.requests) < 2 and time.monotonic() < deadline:
        time.sleep(0.01)
    client.send_signal(sig)
    err = client.communicate(timeout=10)[1]
    assert client.returncode == cli.EXIT_STOPPED
    assert server.requests[-1][:2] == STOP
    assert "Traceback" not in err


def test_stop(server):
    server.replies = [(202, RUNNING)]
    assert run_cli(server, "stop", "-r", RUN) == 0
    assert server.requests[0][:2] == STOP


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
    [*LOAD, "--sub", "Loc"],
    [*LOAD, "--sub", "Loc=A", "--sub", "Loc=B"],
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
