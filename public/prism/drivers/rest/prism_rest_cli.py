#! /usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2026
Martin Guthrie

Start a script that is loaded in Prism, and exchange JSON with it, see README.md.
Copy this file to any computer, it needs only Python 3.
"""
import argparse
import hashlib
import http.client
import json
import os
import ssl
import sys
import time
from urllib.parse import quote, urlsplit

TOKEN_ENV = "PRISM_REST_TOKEN"
URL_DEFAULT = "http://127.0.0.1:6590"
API = "/api/v1"
REQUEST_TIMEOUT_SEC = 10
RUN_TIMEOUT_SEC = 300
POLL_SEC = 0.5
STATE_DONE = "DONE"
RESULT_PASS = "PASS"

EXIT_OK = 0
EXIT_NOT_PASS = 1
EXIT_ERROR = 2

EPILOG = """
The token, rest_api_token in Prism's settings.json, is read from {token}.

examples:
  prism_rest_cli.py play -t JIG1 --data '{{"fw": "1.2.3"}}'
  prism_rest_cli.py --url http://192.168.1.20:6590 status
  prism_rest_cli.py message -r 9f2c41d07ab3e658 --data @reading.json

exit code:
  {ok}  PASS, or the request was accepted
  {not_pass}  the run ended with any other result
  {error}  refused, Prism could not be reached, or the result was not seen in time
""".format(token=TOKEN_ENV, ok=EXIT_OK, not_pass=EXIT_NOT_PASS, error=EXIT_ERROR)


class CliError(Exception):
    pass


class PinnedConnection(http.client.HTTPSConnection):
    """ HTTPS to a server that has the site's cert.pem, the host name is not checked """

    def __init__(self, *args, cert, **kwargs):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE  # connect() compares the certificate
        super().__init__(*args, context=context, **kwargs)
        with open(cert) as f:
            self._pinned = hashlib.sha256(ssl.PEM_cert_to_DER_cert(f.read())).digest()

    def connect(self):
        super().connect()
        if hashlib.sha256(self.sock.getpeercert(True)).digest() != self._pinned:
            self.close()
            raise CliError("the server's certificate is not the one given by --cert")


class Prism:
    """ The REST API of one Prism """

    def __init__(self, url, cert, token):
        self._url = urlsplit(url)
        if self._url.scheme not in ("http", "https") or not self._url.hostname:
            raise CliError("--url must be like {}".format(URL_DEFAULT))
        if cert and self._url.scheme != "https":
            raise CliError("--cert needs an https:// --url")
        self._cert = cert
        self._token = token

    def _connection(self):
        where = {"host": self._url.hostname, "port": self._url.port,
                 "timeout": REQUEST_TIMEOUT_SEC}
        if self._url.scheme == "http":
            return http.client.HTTPConnection(**where)
        if self._cert:
            return PinnedConnection(cert=self._cert, **where)
        return http.client.HTTPSConnection(**where)

    def request(self, method, route, body=None):
        """ :return: the JSON reply, raises CliError if refused, OSError if not reached """
        connection = self._connection()
        try:
            connection.request(method, API + route,
                               body=None if body is None else json.dumps(body),
                               headers={"Authorization": "Bearer " + self._token,
                                        "Content-Type": "application/json"})
            response = connection.getresponse()
            text = response.read().decode(errors="replace")
        except http.client.HTTPException as e:
            raise ConnectionError("bad reply: {!r}".format(e)) from e
        finally:
            connection.close()
        try:
            reply = json.loads(text)
        except ValueError:
            raise CliError("HTTP {}, the reply is not JSON, is this Prism?".format(
                response.status)) from None
        if response.status >= 300:
            error = reply.get("error", text) if isinstance(reply, dict) else text
            raise CliError("HTTP {}: {}".format(response.status, error))
        return reply


def show(reply):
    print(json.dumps(reply), flush=True)


def read_data(text):
    """ --data, JSON or @<file with JSON> """
    try:
        if text.startswith("@"):
            with open(text[1:], encoding="utf-8") as f:
                text = f.read()
        return json.loads(text)
    except ValueError as e:
        raise CliError("--data is not valid JSON: {}".format(e)) from e


def cmd_play(prism, args):
    body = {"target": args.target}
    if args.channel is not None:
        body["channel"] = args.channel
    if args.data is not None:
        body["data"] = read_data(args.data)
    end = time.monotonic() + args.timeout
    accepted = prism.request("POST", "/play", body)
    show(accepted)
    if args.no_wait:
        return EXIT_OK

    problem = "it is still running"
    while time.monotonic() < end:
        try:
            status = prism.request("GET", "/runs/" + accepted["run"])
        except OSError as e:  # the network can come back before the timeout
            problem = str(e)
        else:
            problem = "it is still running"
            if status["state"] == STATE_DONE:
                show(status)
                return EXIT_OK if status["result"] == RESULT_PASS else EXIT_NOT_PASS
        time.sleep(POLL_SEC)
    raise CliError("no result of run {} after {} s: {}".format(
        accepted["run"], args.timeout, problem))


def cmd_message(prism, args):
    body = {"run": args.run, "data": read_data(args.data)}
    if args.item is not None:
        body["item"] = args.item
    show(prism.request("POST", "/message", body))
    return EXIT_OK


def cmd_status(prism, args):
    show(prism.request("GET", "/runs/" + quote(args.run, safe="") if args.run else "/targets"))
    return EXIT_OK


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Start a script loaded in Prism, and exchange JSON with it",
        formatter_class=argparse.RawDescriptionHelpFormatter, epilog=EPILOG)
    parser.add_argument("--url", default=URL_DEFAULT, help="Prism, default %(default)s")
    parser.add_argument("--cert", help="the site's cert.pem, if Prism has use_https")
    commands = parser.add_subparsers(dest="command", required=True)

    play = commands.add_parser("play", help="start a script, and wait for its result")
    play.add_argument("-t", "--target", required=True, help="name in the script's rest driver")
    play.add_argument("-c", "--channel", type=int, help="default is any free channel")
    play.add_argument("--data", metavar="JSON|@FILE", help="start data for the script")
    play.add_argument("--timeout", type=float, default=RUN_TIMEOUT_SEC,
                      help="seconds to wait for the result, default %(default)s")
    play.add_argument("--no-wait", action="store_true", help="do not wait for the result")
    play.set_defaults(func=cmd_play)

    message = commands.add_parser("message", help="send JSON to a running script")
    message.add_argument("-r", "--run", required=True, help="run ID, printed by play")
    message.add_argument("-i", "--item", help="refuse it unless this test item is running")
    message.add_argument("--data", metavar="JSON|@FILE", required=True)
    message.set_defaults(func=cmd_message)

    status = commands.add_parser("status", help="show one run, or every target")
    status.add_argument("-r", "--run", help="run ID, default is every target")
    status.set_defaults(func=cmd_status)
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    try:
        token = os.environ.get(TOKEN_ENV)
        if not token:
            raise CliError("{} is not set".format(TOKEN_ENV))
        return args.func(Prism(args.url, args.cert, token), args)
    except (CliError, OSError, ValueError) as e:
        print("prism_rest_cli: {}".format(e), file=sys.stderr)
        return EXIT_ERROR


if __name__ == '__main__':
    sys.exit(main())
