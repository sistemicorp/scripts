#! /usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2026
Martin Guthrie

Load and start a script in Prism, and exchange JSON with it, see README.md.
Copy this file to any computer, it needs only Python 3.
"""
import argparse
import hashlib
import http.client
import json
import os
import signal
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
RETRY_SEC = 5  # how often --wait tries again
LOST_AFTER_SEC = 60  # Prism stops the test if it is not polled for this long
STOP_TIMEOUT_SEC = 5  # GitHub kills a cancelled job after about 10
STATE_DONE = "DONE"
STATE_NOT_RUN = "NOT_RUN"
HTTP_CONFLICT = 409
RESULT_PASS = "PASS"

EXIT_OK = 0
EXIT_NOT_PASS = 1
EXIT_ERROR = 2
EXIT_STOPPED = 130

EPILOG = """
The token, rest_api_token in Prism's settings.json, is read from {token}.

examples:
  prism_rest_cli.py run --script public/prism/scripts/P1/P1_CI.scr --sub Loc=TEST
  prism_rest_cli.py play -t JIG1 --data '{{"fw": "1.2.3"}}'
  prism_rest_cli.py --url http://192.168.1.20:6590 status
  prism_rest_cli.py message -r 9f2c41d07ab3e658 --data @reading.json

exit code:
  {ok}  PASS, or the request was accepted
  {not_pass}  the run ended with any other result
  {error}  refused, the test did not run, Prism could not be reached, or the result was not
     seen in time
  {stopped}  stopped by Ctrl-C or SIGTERM
""".format(token=TOKEN_ENV, ok=EXIT_OK, not_pass=EXIT_NOT_PASS, error=EXIT_ERROR,
           stopped=EXIT_STOPPED)


class CliError(Exception):
    pass


class Refused(CliError):
    """ Prism's error reply """

    def __init__(self, status, text):
        super().__init__("HTTP {}: {}".format(status, text))
        self.status = status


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

    def _connection(self, timeout):
        where = {"host": self._url.hostname, "port": self._url.port, "timeout": timeout}
        if self._url.scheme == "http":
            return http.client.HTTPConnection(**where)
        if self._cert:
            return PinnedConnection(cert=self._cert, **where)
        return http.client.HTTPSConnection(**where)

    def request(self, method, route, body=None, timeout=REQUEST_TIMEOUT_SEC):
        """ :return: the JSON reply, raises CliError if refused, OSError if not reached """
        connection = self._connection(timeout)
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
            raise Refused(response.status, error)
        return reply


def show(reply):
    print(json.dumps(reply), flush=True)


def log(text):
    print("prism_rest_cli: {}".format(text), file=sys.stderr, flush=True)


def limits(m):
    """ The limits of a measurement as text """
    low, high = m.get("min"), m.get("max")
    if low is None and high is None:
        return ""
    if high is None:
        return ">= {}".format(low)
    return "<= {}".format(high) if low is None else "{} to {}".format(low, high)


def failed_rows(status):
    """ (item, result, message, measurement, value, limits) of what failed """
    rows = []
    for item in status.get("failed_items") or []:
        first = (item["item"], item["result"], item["fail_msg"].get("msg", ""))
        measured = [(m["name"].rsplit(".", 1)[-1], "{} {}".format(m["value"], m["unit"]), limits(m))
                    for m in item["measurements"]]
        rows += [first + m for m in measured or [("", "", "")]]
    return rows


def show_failed(status):
    if status.get("error"):
        log(status["error"])
    for row in failed_rows(status):
        log("failed: " + ", ".join(cell for cell in row if cell))


def write_summary(path, status):
    """ Append the result to the file as Markdown """
    def table(*rows):
        def line(cells):
            cells = [" ".join(str(c).split()).replace("&", "&amp;").replace("<", "&lt;")
                     .replace("|", "\\|") for c in cells]
            return "| {} |".format(" | ".join(cells))
        return [line(rows[0]), "|" + "---|" * len(rows[0]), *map(line, rows[1:]), ""]

    result = status["result"] or status["state"]
    facts = [("Script", status.get("script")), ("Target", status["target"]),
             ("Channel", status["channel"]), ("Result record", status.get("ruid")),
             ("Error", status.get("error"))]
    lines = ["## Prism: {}".format(result), "",
             *table(("", ""), *[f for f in facts if f[1] is not None])]
    failed = failed_rows(status)
    if failed:
        lines += table(("Failed item", "Result", "Message", "Measurement", "Value", "Limits"),
                       *failed)
    if status.get("script_result") is not None:
        # indented, so no text in it can end the code block
        text = json.dumps(status["script_result"], indent=2, ensure_ascii=False)
        lines += ["Script result:", "", *["    " + line for line in text.splitlines()], ""]
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def finish(status, args):
    """ Show the run that has ended
    :return: exit code """
    show(status)
    show_failed(status)
    if args.summary:
        write_summary(args.summary, status)
    if status["state"] == STATE_NOT_RUN:
        return EXIT_ERROR
    return EXIT_OK if status["result"] == RESULT_PASS else EXIT_NOT_PASS


def read_data(text):
    """ --data, JSON or @<file with JSON> """
    try:
        if text.startswith("@"):
            with open(text[1:], encoding="utf-8") as f:
                text = f.read()
        return json.loads(text)
    except ValueError as e:
        raise CliError("--data is not valid JSON: {}".format(e)) from e


def stop_run(prism, run):
    """ Prism still runs the teardown item.  An error is only shown """
    try:
        prism.request("POST", "/runs/{}/stop".format(quote(run, safe="")),
                      timeout=STOP_TIMEOUT_SEC)
        log("stopped run {}".format(run))
    except (CliError, OSError) as e:
        log("run {} was not stopped: {}".format(run, e))


def wait_run(prism, run, timeout):
    """ Poll until the run has ended.  Stop it on a timeout, Ctrl-C or SIGTERM
    :return: its status """
    end = time.monotonic() + timeout
    problem = "it is still running"
    try:
        while time.monotonic() < end:
            try:
                status = prism.request("GET", "/runs/" + run)
            except OSError as e:  # the network can come back before the timeout
                problem = str(e)
            else:
                problem = "it is still running"
                if status["state"] in (STATE_DONE, STATE_NOT_RUN):
                    return status
            time.sleep(POLL_SEC)
    except KeyboardInterrupt:
        stop_run(prism, run)
        raise
    stop_run(prism, run)
    raise CliError("no result of run {} after {} s: {}".format(run, timeout, problem))


def parse_subs(items):
    subs = {}
    for item in items:
        key, sep, value = item.partition("=")
        if not sep or not key:
            raise CliError("--sub {} must be KEY=VALUE".format(item))
        if key in subs:
            raise CliError("--sub {} is given twice".format(key))
        subs[key] = value
    return subs


def cmd_run(prism, args):
    body = {"script": args.script, "subs": parse_subs(args.subs), "lost_after": LOST_AFTER_SEC}
    if args.channel is not None:
        body["channel"] = args.channel
    if args.data is not None:
        body["data"] = read_data(args.data)
    if args.operator is not None:
        body["operator"] = args.operator
    end = time.monotonic() + args.wait
    shown = None
    while True:
        status = None
        try:
            accepted = prism.request("POST", "/load", body)
            show(accepted)
            status = wait_run(prism, accepted["run"], args.timeout)
            if status["state"] != STATE_NOT_RUN or not status["retry"]:
                break
            problem = status["error"]
        except (Refused, ConnectionRefusedError) as e:  # Prism can be restarting
            if isinstance(e, Refused) and e.status != HTTP_CONFLICT:
                raise
            if time.monotonic() >= end:
                raise
            problem = str(e)
        if time.monotonic() >= end:
            break
        if problem != shown:
            log("waiting: {}".format(problem))
            shown = problem
        time.sleep(min(RETRY_SEC, max(end - time.monotonic(), 0)))
    return finish({**status, "script": accepted["script"]}, args)


def cmd_play(prism, args):
    body = {"target": args.target}
    if args.channel is not None:
        body["channel"] = args.channel
    if args.data is not None:
        body["data"] = read_data(args.data)
    accepted = prism.request("POST", "/play", body)
    show(accepted)
    if args.no_wait:
        return EXIT_OK
    return finish(wait_run(prism, accepted["run"], args.timeout), args)


def cmd_stop(prism, args):
    show(prism.request("POST", "/runs/{}/stop".format(quote(args.run, safe=""))))
    return EXIT_OK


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
        description="Load and start a script in Prism, and exchange JSON with it",
        formatter_class=argparse.RawDescriptionHelpFormatter, epilog=EPILOG)
    parser.add_argument("--url", default=URL_DEFAULT, help="Prism, default %(default)s")
    parser.add_argument("--cert", help="the site's cert.pem, if Prism has use_https")
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser(
        "run", help="load a script, run it once, and unload it",
        description="Load a script, run it once, and unload it.  Nobody has to log in to Prism.")
    run.add_argument("--script", required=True,
                     help="path on the station, public/prism/scripts/...")
    run.add_argument("--sub", dest="subs", action="append", default=[], metavar="KEY=VALUE",
                     help="value of a script sub, can be repeated")
    run.add_argument("-c", "--channel", type=int, help="default is 0")
    run.add_argument("--operator", help="operator in the result record, default is rest")
    run.add_argument("--wait", type=float, default=0, metavar="SEC",
                     help="seconds to try again while the hardware or Prism is busy, "
                          "default %(default)s")
    run.set_defaults(func=cmd_run)

    play = commands.add_parser("play", help="start a loaded script, and wait for its result")
    play.add_argument("-t", "--target", required=True, help="name in the script's rest driver")
    play.add_argument("-c", "--channel", type=int, help="default is any free channel")
    play.add_argument("--no-wait", action="store_true", help="do not wait for the result")
    play.set_defaults(func=cmd_play)

    for command in (run, play):
        command.add_argument("--data", metavar="JSON|@FILE", help="start data for the script")
        command.add_argument("--timeout", type=float, default=RUN_TIMEOUT_SEC,
                             help="seconds to wait for the result, then the test is stopped, "
                                  "default %(default)s")
        command.add_argument("--summary", metavar="FILE",
                             help="append the result to a file as Markdown, such as "
                                  "$GITHUB_STEP_SUMMARY")

    stop = commands.add_parser("stop", help="stop a test, its teardown still runs")
    stop.add_argument("-r", "--run", required=True, help="run ID, printed by run and play")
    stop.set_defaults(func=cmd_stop)

    message = commands.add_parser("message", help="send JSON to a running script")
    message.add_argument("-r", "--run", required=True, help="run ID, printed by play")
    message.add_argument("-i", "--item", help="refuse it unless this test item is running")
    message.add_argument("--data", metavar="JSON|@FILE", required=True)
    message.set_defaults(func=cmd_message)

    status = commands.add_parser("status", help="show one run, or every target")
    status.add_argument("-r", "--run", help="run ID, default is every target")
    status.set_defaults(func=cmd_status)
    return parser.parse_args(argv)


def _on_sigterm(_signum, _frame):
    raise KeyboardInterrupt


def main(argv=None):
    args = parse_args(argv)
    previous = signal.signal(signal.SIGTERM, _on_sigterm)
    try:
        token = os.environ.get(TOKEN_ENV)
        if not token:
            raise CliError("{} is not set".format(TOKEN_ENV))
        return args.func(Prism(args.url, args.cert, token), args)
    except (CliError, OSError, ValueError) as e:
        log(e)
        return EXIT_ERROR
    except KeyboardInterrupt:
        return EXIT_STOPPED
    finally:
        signal.signal(signal.SIGTERM, previous)


if __name__ == '__main__':
    sys.exit(main())
