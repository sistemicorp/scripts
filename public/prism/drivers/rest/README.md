# REST Driver

Lets a program on the same computer or LAN start a loaded script, send it JSON while it runs, and
read its result.  Prism has the web server, on its own port 6590.

There is no hardware.  Use it with any other drivers, or on its own.

## Safety

* **Prism does not check that starting is safe.**  A client can start a test while someone has their
  hands in the jig.  The client is responsible for that.
* Prism does not know which jigs hold a DUT.  With more than one channel, a client that does not
  give a channel can start an empty jig.
* Anyone with the token can start tests.  With plain HTTP the token can be read on the network, so
  use `use_https`.

## Set Up

1. Set `rest_api_token` in Prism's `public/settings.json`, at least 16 characters, and restart
   Prism.  There is one token for all clients.  Without it the API is off.  Generate one with
   `python3 -c "import secrets; print(secrets.token_urlsafe(24))"`
2. Add the driver to the script.
   * `name` is required, clients use it as the target.  1 to 32 letters, digits, `_` or `-`.
   * `channels` is 1 to 8, default 1.  It must match the script's other drivers.
   ```
   "drivers": [["public.prism.drivers.rest.hwdrv_rest", {"name": "JIG1", "channels": 1}]]
   ```
3. An operator loads the script and presses Start Testing, as usual.  Leave the browser open.

Two loaded scripts can't have the same `name`.  The Start button and jig switches still work.

`prism.sh -b` (bridge network) does not publish the port, so clients on the LAN can't use it.

## Test Program

```python
from public.prism.drivers.rest.Rest import DRIVER_TYPE

drivers = self.shared_state.get_drivers(self.chan, type=DRIVER_TYPE)
self.rest = drivers[0]["obj"]["hwdrv"]
```

| Method | |
|---|---|
| `get_play_data()` | The data sent with the start, the same for the whole run.  `None` if there is none, or the operator started the test |
| `get_message(timeout=10, aborted=None)` | Waits for the next message.  Returns `{"success": True, "data": ...}`, or `{"success": False, "data": None, "err": "Timeout"}` (or `"Aborted"`) |
| `set_result(data)` | Returns any JSON, up to 1 MB, to the client.  It can be called again, to report progress.  Raises `ValueError` if it is not valid JSON |

* Pass `aborted=self.aborted` to `get_message()`, so Stop ends the wait.
* Set the item's `timeout` longer than the `get_message()` timeout.
* A client can send any JSON, so check it before use.
* Data and messages are not added to the result record.  Use `add_key()` or a measurement.
* The queue holds 100 messages.  When it is full the oldest is dropped, and when the run ends it is
  cleared.  Both are in the Prism log.

Example script: [rest_0.scr](../../scripts/example/rest_v0/rest_0.scr)

`prism_dev.py` and headless mode have no REST API.  The script runs, `get_play_data()` returns `None`
and `get_message()` times out.

## Command Line Client

`prism_rest_cli.py` needs only Python 3.  Copy it to any computer.

```bash
export PRISM_REST_TOKEN=<rest_api_token>

# start the example, any free channel, without waiting for its result
./prism_rest_cli.py play -t JIG1 --data '{"fw": "1.2.3"}' --no-wait
{"run": "9f2c41d07ab3e658", "target": "JIG1", "channel": 0}

# send the reading that item TST020_messages is waiting for
./prism_rest_cli.py message -r 9f2c41d07ab3e658 -i TST020_messages --data '{"vdd_mv": 3300}'

# poll the run
./prism_rest_cli.py status -r 9f2c41d07ab3e658
```

* Without `--no-wait`, `play` waits for the result and prints it.
* `-c 1` starts channel 1.  `--data @file.json` reads a file.
* `status` alone lists every target, its channels and their latest runs.
* From another computer add `--url http://<Prism IP>:6590`.  If Prism has `use_https`, use
  `--url https://<Prism IP>:6590 --cert cert.pem`, with a copy of the site's `cert.pem`.

| Exit code | Meaning |
|---|---|
| 0 | PASS, or the request was accepted |
| 1 | The run ended with any other result |
| 2 | Refused, Prism could not be reached, or the result was not seen in time |

## HTTP

Send `Authorization: Bearer <token>` with every request.

| Request | Body | Reply |
|---|---|---|
| `POST /api/v1/play` | `target`, optional `channel` and `data` | `202` `{"run", "target", "channel"}` |
| `POST /api/v1/message` | `run`, `data`, optional `item` | `202` `{"queued", "dropped"}` |
| `GET /api/v1/runs/<run>` | | `200`, the run |
| `GET /api/v1/targets` | | `200` `{"targets": [...]}` |

`data` is any JSON value.  A body can be up to 1 MB.

```bash
curl -X POST http://127.0.0.1:6590/api/v1/play -H "Authorization: Bearer $PRISM_REST_TOKEN" \
  -H "Content-Type: application/json" -d '{"target": "JIG1", "data": {"fw": "1.2.3"}}'
```

A run looks like this:

```json
{
  "run": "9f2c41d07ab3e658", "target": "JIG1", "channel": 0,
  "state": "RUNNING", "progress": 50,
  "module": "public.prism.scripts.example.rest_v0.rest00xx", "item": "TST020_messages",
  "result": null, "ruid": null, "script_result": null
}
```

* `state` is `STARTING`, `RUNNING` or `DONE`.  `result` and `ruid` (the ID of the result record)
  are set when it is `DONE`.
* Messages are refused until the state is `RUNNING`, so poll first.
* `item` is the test item that is running.  Send it back in a message, and the message is refused
  if the script has moved on.
* The last 10 finished runs of each channel are kept, until the script is exited.

An error is `{"error": "<reason>"}`:

| Code | Reason |
|---|---|
| `401` | The token is missing or wrong |
| `404` | No loaded script has the target or channel, or the run is not known |
| `409` | Play: no free channel.  Message: the run, or its `item`, is not running |
| `413`, `422` | The body is too big, or is not what the request needs |
| `503` | The API is off, `rest_api_token` is not set |

## GitHub CI

See [README_github_prism_ci.md](README_github_prism_ci.md) to test firmware from a GitHub workflow.
