"""Tests for public/prism/drivers/rest: the driver, and the scripts that use it.

Run from the scripts repo root: python -m pytest tests
The tests call the driver as Prism does.  Spec: docs/design/rest-api/spec.md in the Prism repo.
"""
import logging
import threading

import jstyleson
import pytest

from core.const import REST_STATE
from core.shared_state import SharedState
from prism_dev import ChanCon
from public.prism.api import ResultAPI
from public.prism.drivers.rest import hwdrv_rest
from public.prism.drivers.rest.Rest import Rest, MESSAGES_MAX, RESULT_MAX_BYTES, RUNS_KEPT

MODULE = "public.prism.scripts.example.rest_v0.rest00xx"
ITEM, NEXT_ITEM = "TST020_messages", "TST030_measure"
PASS, FAIL = ResultAPI.RECORD_RESULT_PASS, ResultAPI.RECORD_RESULT_FAIL
DATA = {"fw": "1.2.3", "any": [1, None, "é"]}
TIMEOUT = {"success": False, "data": None, "err": "Timeout"}


@pytest.fixture
def rest():
    return Rest("JIG1", 0, logging.getLogger("test.rest"))


def start(rest, data=None):
    """An accepted play, that has reached the first item"""
    run = rest.play(data)
    rest.on_start()
    rest.on_item(MODULE, ITEM)
    return run


def read(rest):
    return rest.get_message(timeout=0)


# ---- driver arguments --------------------------------------------------------------------------

def test_one_driver_item_per_channel():
    num, driver_type, drivers = hwdrv_rest.HWDriver().discover_channels(
        {"name": "JIG1", "channels": 2})
    assert (num, driver_type) == (2, "REST")
    assert [d["id"] for d in drivers] == [0, 1]
    assert {d["claim"] for d in drivers} == {"rest:JIG1"}
    assert drivers[0]["rest"] is drivers[0]["hwdrv"] is not drivers[1]["rest"]


@pytest.mark.parametrize("args, error", [
    (None, "name"),
    ({"name": ""}, "name"),
    ({"name": "JIG 1"}, "name"),
    ({"name": "J" * 33}, "name"),
    ({"name": 1}, "name"),
    ({"name": "JIG1", "channels": 0}, "channels"),
    ({"name": "JIG1", "channels": 9}, "channels"),
    ({"name": "JIG1", "channels": True}, "channels"),
    ({"name": "JIG1", "chans": 2}, "unknown argument: chans"),
])
def test_bad_arguments(args, error):
    """[Unhappy]"""
    with pytest.raises(ValueError, match=error):
        hwdrv_rest.HWDriver().discover_channels(args)


# ---- start -------------------------------------------------------------------------------------

def test_play_closes_the_jig_once(rest):
    assert rest.jig_closed_detect() is False
    assert rest.play(DATA)
    assert [rest.jig_closed_detect() for _ in range(4)] == [True, False, False, False]


def test_play_uses_the_run_id_of_prism(rest):
    """Prism makes the run ID if a client loaded the script"""
    assert rest.play(DATA, "0123456789abcdef") == "0123456789abcdef"
    assert rest.status("0123456789abcdef")["state"] == REST_STATE.STARTING


def test_play_before_the_first_poll(rest):
    """[Edge] Scenario: A play arrives right after the script loads"""
    rest.play(DATA)
    assert [rest.jig_closed_detect() for _ in range(3)] == [False, True, False]


def test_second_play_is_refused_until_the_run_ends(rest):
    """[Unhappy] Scenario: Two plays are sent together"""
    first = rest.play(DATA)
    assert rest.play(DATA) is None
    rest.on_start()
    assert rest.play(DATA) is None
    rest.on_end(PASS, "ruid")
    assert rest.play(DATA) not in (None, first)
    assert [rest.jig_closed_detect() for _ in range(3)] == [False, True, False]


def test_play_data_lasts_for_the_run(rest):
    """Scenario: A late item reads the start data"""
    start(rest, DATA)
    rest.get_play_data()["fw"] = "changed by an item"
    rest.jig_closed_detect()  # Prism polls during a run
    rest.on_item(MODULE, NEXT_ITEM)
    assert rest.get_play_data() == DATA


def test_operator_start_has_no_play_data(rest):
    """[Edge] the data of the run before is not used"""
    start(rest, DATA)
    rest.on_end(PASS, "ruid")
    rest.on_start()
    assert rest.get_play_data() is None
    assert rest.status()["state"] == REST_STATE.RUNNING


# ---- messages ----------------------------------------------------------------------------------

def test_messages_are_read_in_order(rest):
    run = start(rest)
    assert rest.message(run, DATA) == (1, 0)
    assert rest.message(run, None) == (2, 0)
    assert read(rest) == {"success": True, "data": DATA}
    assert read(rest) == {"success": True, "data": None}
    assert read(rest) == TIMEOUT


def test_message_ends_the_wait(rest):
    run = start(rest)
    sender = threading.Timer(0.1, rest.message, (run, DATA))
    sender.start()
    assert rest.get_message(timeout=5)["data"] == DATA


def test_abort_ends_the_wait(rest):
    """[Unhappy] the operator stops the test, a waiting message is not used"""
    aborted = threading.Event()
    aborted.set()
    rest.message(start(rest), DATA)
    assert rest.get_message(timeout=5, aborted=aborted) == {
        "success": False, "data": None, "err": "Aborted"}


def test_full_queue_drops_the_oldest(rest, caplog):
    """[Edge] Scenario: The queue overflows"""
    run = start(rest)
    replies = [rest.message(run, n) for n in range(MESSAGES_MAX + 1)]
    assert replies[-2:] == [(MESSAGES_MAX, 0), (MESSAGES_MAX, 1)]
    assert "target JIG1, channel 0: message queue is full" in caplog.text
    assert read(rest)["data"] == 1


def test_queue_is_cleared_at_the_end(rest, caplog):
    """Scenario: Messages are left at the end"""
    caplog.set_level(logging.INFO)
    run = start(rest)
    for n in range(3):
        rest.message(run, n)
    rest.on_end(PASS, "ruid")
    assert "cleared 3 unread messages" in caplog.text
    start(rest)
    assert read(rest) == TIMEOUT


def test_message_needs_a_running_run(rest):
    """[Unhappy] refused before the start, after the end, and for another run"""
    run = rest.play(None)
    assert rest.message(run, DATA) is None
    rest.on_start()
    assert rest.message("other", DATA) is None
    rest.on_end(PASS, "ruid")
    assert rest.message(run, DATA) is None
    start(rest)
    assert rest.message(run, DATA) is None
    assert read(rest) == TIMEOUT


def test_message_for_an_item(rest, caplog):
    """[Edge] Scenario: The item does not read its message, and [Unhappy] The script has moved on"""
    run = start(rest)
    assert rest.message(run, "for the item", item=ITEM) == (1, 0)
    assert rest.message(run, "for the run") == (2, 0)
    rest.on_item(MODULE, NEXT_ITEM)
    assert "removed 1 unread messages for " + ITEM in caplog.text
    assert rest.message(run, "too late", item=ITEM) is None
    assert read(rest)["data"] == "for the run"
    assert read(rest) == TIMEOUT


# ---- result and status -------------------------------------------------------------------------

def test_status_of_a_run(rest):
    assert rest.status() is None
    run = rest.play(DATA)
    status = {"run": run, "state": REST_STATE.STARTING, "module": None, "item": None,
              "result": None, "ruid": None, "script_result": None}
    assert rest.status() == status

    rest.on_start()
    rest.on_item(MODULE, ITEM)
    rest.set_result({"step": 1})
    rest.set_result({"step": 2})
    status.update(state=REST_STATE.RUNNING, module=MODULE, item=ITEM, script_result={"step": 2})
    assert rest.status(run) == status

    rest.on_end(PASS, "ruid-1")
    status.update(state=REST_STATE.DONE, module=None, item=None, result=PASS, ruid="ruid-1")
    assert rest.status(run) == status


def test_finished_runs_are_kept(rest):
    """Scenario: The channel has been started again"""
    runs = []
    for n in range(RUNS_KEPT + 1):
        runs.append(start(rest))
        rest.on_end(PASS, str(n))
    current = start(rest)
    assert rest.status(runs[0]) is None
    assert [rest.status(r)["ruid"] for r in runs[1:]] == [str(n) for n in range(1, RUNS_KEPT + 1)]
    assert rest.status()["run"] == current


@pytest.mark.parametrize("data", [
    {1, 2}, float("nan"), "\ud800", "x" * RESULT_MAX_BYTES,
], ids=["set", "nan", "bad unicode", "too big"])
def test_bad_result(rest, data):
    """[Unhappy] the result set before is kept"""
    run = start(rest)
    rest.set_result("good")
    with pytest.raises(ValueError):
        rest.set_result(data)
    assert rest.status(run)["script_result"] == "good"


# ---- example scripts, run with prism_dev's channel ---------------------------------------------

REST_EXAMPLE = "public/prism/scripts/example/rest_v0/rest_0.scr"
GITHUB_EXAMPLE = "public/prism/scripts/example/prod_v0/githubci_0.scr"


def load(path):
    with open(path) as f:
        return jstyleson.load(f)


def run_example(monkeypatch, script, data, message=None):
    """Run a script as if a client had started it
    :param message: sent before the script waits for one
    :return: result of the run, script_result
    """
    rests = []

    def discover(self, args):
        rests.append(Rest(args["name"], 0, logging.getLogger("test.rest")))
        run = start(rests[0], data)
        if message is not None:
            rests[0].message(run, message)
        return 1, "REST", [{"id": 0, "hwdrv": rests[0], "rest": rests[0]}]

    monkeypatch.setattr(hwdrv_rest.HWDriver, "discover_channels", discover)
    return run_channel(monkeypatch, script), rests[0].status()["script_result"]


def run_channel(monkeypatch, script):
    con = ChanCon(0, script, SharedState(), "test.scr")
    monkeypatch.setattr(con.record, "record_publish", lambda: None)  # no result file
    con.run()
    return con.record.record_meta_get_result()


@pytest.mark.parametrize("message, result", [
    ({"vdd_mv": 3300}, PASS),
    ({"vdd_mv": 5000}, FAIL),    # [Unhappy] over the limit
    ({"vdd_mv": "3300"}, FAIL),  # [Unhappy] not a number
    ([], FAIL),                  # [Unhappy] not an object
])
def test_rest_example(monkeypatch, message, result):
    got, script_result = run_example(monkeypatch, load(REST_EXAMPLE), {"fw": "1.2.3"}, message)
    assert got == result
    if result == PASS:
        assert script_result == {"vdd_mv": 3300, "vdd_result": PASS}


@pytest.mark.parametrize("artifact, result", [
    ("actions-runner/_work/a.txt", PASS),
    ("settings.json", FAIL),                    # [Unhappy] not in the actions-runner folder
    ("actions-runner/../settings.json", FAIL),  # [Unhappy]
])
def test_github_example(tmp_path, monkeypatch, artifact, result):
    script = load(GITHUB_EXAMPLE)
    work = tmp_path / "public" / "actions-runner" / "_work"
    work.mkdir(parents=True)
    (work / "a.txt").write_text("firmware")
    (tmp_path / "public" / "settings.json").write_text("{}")
    monkeypatch.chdir(tmp_path)
    data = {"artifact": artifact, "commit": "abc123"}
    got, script_result = run_example(monkeypatch, script, data)
    assert got == result
    if result == PASS:
        assert script_result == {"artifact": "a.txt", "characters": len("firmware")}
    else:
        assert "is not in" in script_result["error"]


def test_prism_dev_does_not_wait_for_a_client(monkeypatch, caplog):
    """[Edge] prism_dev has no REST API, so no client can start the script"""
    script = load(REST_EXAMPLE)
    script["tests"][0]["items"][2]["enable"] = False  # it waits for a message
    assert run_channel(monkeypatch, script) == PASS
    assert "prism_dev has no REST API" in caplog.text
