# REST Driver

Lets a program on the same computer or LAN start a script, send it JSON while it runs, and read its
result.  Prism has the web server, on its own port 6590.

There is no hardware.  Use it with any other drivers, or on its own.

## Safety

* **Prism does not check that starting is safe.**  A client can start a test while someone has their
  hands in the jig.  The client is responsible for that.
* Prism does not know which jigs hold a DUT.  With more than one channel, a client that does not
  give a channel can start an empty jig.
* Anyone with the token can start tests, and load any script on the station that lists this driver.
  With plain HTTP the token can be read on the network, so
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
3. Choose who loads the script:
   * **The client** (`run`, `/load`): Prism loads the script, runs one channel once and unloads it.
     Nobody has to log in.  Use it for CI.
   * **An operator** (`play`, `/play`): loads the script and presses Start Testing, as usual.  Leave the
     browser open.  Use it for production, or many short tests.

Two loaded scripts can't have the same `name`.  The Start button and jig switches still work.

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

# load a script, run it once, unload it, and wait for the result
./prism_rest_cli.py run --script public/prism/scripts/example/prod_v0/githubci_0.scr \
    --data '{"artifact": "actions-runner/a.txt", "commit": "abc123"}' --wait 600

# start the example that an operator has loaded, any free channel, without waiting for its result
./prism_rest_cli.py play -t JIG1 --data '{"fw": "1.2.3"}' --no-wait
{"run": "9f2c41d07ab3e658", "target": "JIG1", "channel": 0}

# send the reading that item TST020_messages is waiting for
./prism_rest_cli.py message -r 9f2c41d07ab3e658 -i TST020_messages --data '{"vdd_mv": 3300}'

# poll the run
./prism_rest_cli.py status -r 9f2c41d07ab3e658

# stop it, the teardown item still runs
./prism_rest_cli.py stop -r 9f2c41d07ab3e658
```

* `run`, and `play` without `--no-wait`, wait for the result and print it.  What failed is printed on
  stderr, and `--summary <file>` appends it to a file as Markdown.
* On Ctrl-C, SIGTERM or `--timeout` they stop the test.  If the client of a `run` is killed, Prism stops
  the test after 60 seconds.
* `run --sub Key=Value` sets a script sub, repeat it for each sub.
* `run --wait <seconds>` tries again while the hardware is in use by another script, or Prism restarts.
* `-c 1` starts channel 1.  `--data @file.json` reads a file.
* `status` alone lists every target, its channels and their latest runs.
* From another computer add `--url http://<Prism IP>:6590`.  If Prism has `use_https`, use
  `--url https://<Prism IP>:6590 --cert cert.pem`, with a copy of the site's `cert.pem`.

| Exit code | Meaning |
|---|---|
| 0 | PASS, or the request was accepted |
| 1 | The run ended with any other result |
| 2 | Refused, the test did not run, Prism could not be reached, or the result was not seen in time |
| 130 | Stopped by Ctrl-C or SIGTERM |

## HTTP

Send `Authorization: Bearer <token>` with every request.

| Request | Body | Reply |
|---|---|---|
| `POST /api/v1/play` | `target`, optional `channel` and `data` | `202` `{"run", "target", "channel"}` |
| `POST /api/v1/load` | `script`, optional `subs`, `channel`, `data`, `operator`, `lost_after` | `202` `{"run", "script", "channel"}` |
| `POST /api/v1/message` | `run`, `data`, optional `item` | `202` `{"queued", "dropped"}` |
| `GET /api/v1/runs/<run>` | | `200`, the run |
| `POST /api/v1/runs/<run>/stop` | | `202`, the run |
| `GET /api/v1/targets` | | `200` `{"targets": [...]}` |

`data` is any JSON value.  A body can be up to 1 MB.  `lost_after` is 5 to 3600 seconds: Prism stops the
test if it is not polled for that long.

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
  "result": null, "ruid": null, "script_result": null,
  "failed_items": [], "stopped": false, "error": null, "retry": false
}
```

* `state` is `LOADING`, `STARTING`, `RUNNING`, `DONE` or `NOT_RUN`.  `result` and `ruid` (the ID of the result record)
  are set when it is `DONE`.
* `NOT_RUN`: the script of a `load` did not start, `error` says why.  If `retry` is true, the same load
  can work later.
* `failed_items` has the items that did not pass, with the measurements that failed.
* Messages are refused until the state is `RUNNING`, so poll first.
* `item` is the test item that is running.  Send it back in a message, and the message is refused
  if the script has moved on.
* The last 10 finished runs of each channel are kept, until the script is exited.
  The last 10 of a `load` are kept until Prism restarts.

An error is `{"error": "<reason>"}`:

| Code | Reason |
|---|---|
| `401` | The token is missing or wrong |
| `404` | No loaded script has the target or channel, there is no such script file, or the run is not known |
| `409` | Play: no free channel.  Message: the run, or its `item`, is not running.  Load: `max_runners` scripts are loaded, Prism is being updated, or a health check is critical |
| `413`, `422` | The body is too big, or is not what the request needs |
| `503` | The API is off, `rest_api_token` is not set |

## GitHub CI

See [README_github_prism_ci.md](README_github_prism_ci.md) to test firmware from a GitHub workflow.
