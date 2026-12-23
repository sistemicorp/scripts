"""Tests for public/prism/drivers/brother_ql hwdrv (shared vs per channel printers),
the brother_v0 example, and prism_dev shared driver checks.

Run from the scripts repo root: python -m pytest tests
No printer is used, the pyudev scan is replaced with a fake list.
"""
import json
import os
import subprocess
import sys
import textwrap
import threading
import time
import types

import pytest
from PIL import Image

import prism_dev
from core import test_item
from core.shared_state import SharedState
from public.prism.api import ResultAPI
from public.prism.drivers.brother_ql import hwdrv_brother_ql as hwdrv_module
from public.prism.drivers.brother_ql.hwdrv_brother_ql import BrotherQL, DRIVER_TYPE
from public.prism.scripts.example.brother_v0.brthr00xx import brthr00xx

LP0 = "/dev/usb/lp0"
LP1 = "/dev/usb/lp1"


def printers(*devnodes):
    """ the _find_brother_printers() list, in USB hub port order """
    return [((1, i), d, "Brother", "QL-700", "1-{}".format(i)) for i, d in enumerate(devnodes)]


@pytest.fixture
def notices(monkeypatch):
    """ fake USB scan, :return: list of pub_notice texts """
    sent = []
    monkeypatch.setattr(hwdrv_module.pyudev, "Context", lambda: None)
    monkeypatch.setattr(hwdrv_module, "pub_notice", lambda msg, **kw: sent.append(msg))
    return sent


def discover(monkeypatch, devnodes, args=None):
    monkeypatch.setattr(hwdrv_module.HWDriver, "_find_brother_printers",
                        lambda self, context: printers(*devnodes))
    d = hwdrv_module.HWDriver()
    num, drv_type, drivers = d.discover_channels(args)
    assert drv_type == DRIVER_TYPE
    if num >= 0:
        assert d.num_channels() == num
    return num, drivers


def test_one_printer_per_channel(monkeypatch, notices):
    """ without shared, each printer is a channel, in USB port order (was always 0) """
    num, drivers = discover(monkeypatch, [LP0, LP1])
    assert num == 2
    assert [d["id"] for d in drivers] == [0, 1]
    assert [d["hwdrv"].path for d in drivers] == [LP0, LP1]


def test_shared(monkeypatch, notices):
    num, drivers = discover(monkeypatch, [LP0], {"shared": True})
    assert num == 0
    assert len(drivers) == 1


def test_shared_found_two_is_error(monkeypatch, notices):
    """ [Unhappy] shared but two printers, can't know which one to use """
    num, drivers = discover(monkeypatch, [LP0, LP1], {"shared": True})
    assert num == -1
    assert drivers == []
    assert any("found 2" in n for n in notices)


def test_claims(monkeypatch, notices):
    """ [Unhappy] a second script could load and use the printer of a running script """
    _, drivers = discover(monkeypatch, [LP0, LP1])
    assert [d["claim"] for d in drivers] == ["brother_ql:" + LP0, "brother_ql:" + LP1]


def test_shared_is_not_claimed(monkeypatch, notices):
    """ [Edge] """
    _, drivers = discover(monkeypatch, [LP0], {"shared": True})
    assert "claim" not in drivers[0]


def test_old_only_one_arg_is_refused(monkeypatch, notices):
    """ [Unhappy] only_one is renamed shared, it must not quietly mean one per channel """
    with pytest.raises(ValueError, match="only_one is renamed shared"):
        discover(monkeypatch, [LP0], {"only_one": True})


def test_none_found_is_error(monkeypatch, notices):
    """ [Unhappy] no printer attached """
    num, drivers = discover(monkeypatch, [], {"shared": True})
    assert num == -1
    assert drivers == []


def test_test_label_notice_counts_printers(monkeypatch, notices):
    """ [Edge] the test label loop overwrote the count, the notice said 1 for 2 printers """
    labels = []
    monkeypatch.setattr(BrotherQL, "print_ruid_barcode",
                        lambda self, ruid, chan=0: labels.append(ruid) or True)
    num, _ = discover(monkeypatch, [LP0, LP1], {"test_label": True})
    assert num == 2
    assert labels == ["id0-" + LP0, "id1-" + LP1]
    assert "HWDriver:hwdrv_brother_ql.py: found 2" in notices


def test_test_label_print_fails_is_error(monkeypatch, notices):
    """ [Unhappy] validation fails if the test label does not print """
    monkeypatch.setattr(BrotherQL, "print_ruid_barcode", lambda self, ruid, chan=0: False)
    num, drivers = discover(monkeypatch, [LP0], {"test_label": True})
    assert num == -1
    assert drivers == []


# ---- label files ---------------------------------------------------------------

def test_two_printers_at_the_same_time_print_their_own_label(monkeypatch):
    """ [Unhappy] all printers used the same label files, two jigs that printed together
    got the label of the other jig """
    folders, printed = [], {}
    both_ready = threading.Barrier(2)

    def print_label(self, img_path):
        both_ready.wait(timeout=10)  # both labels are made before either is printed
        folders.append(os.path.dirname(img_path))
        with Image.open(img_path) as img:
            printed[self.id] = img.tobytes()
        both_ready.wait(timeout=10)
        return True

    def print_two(ruids):
        printed.clear()
        threads = [threading.Thread(target=BrotherQL(i, LP0).print_ruid_barcode, args=(ruid,))
                   for i, ruid in enumerate(ruids)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return printed[0], printed[1]

    monkeypatch.setattr(BrotherQL, "_print_label", print_label)
    a, b = print_two(["RUID-A", "RUID-B"])
    assert a != b
    assert print_two(["RUID-A", "RUID-A"]) == (a, a)
    assert print_two(["RUID-B", "RUID-B"]) == (b, b)
    assert not any(os.path.exists(f) for f in folders)  # nothing is left behind


# ---- print step ----------------------------------------------------------------

PRINT_SCRIPT = os.path.join(os.path.dirname(hwdrv_module.__file__), "brother_ql",
                            "brother_ql_print.py")

FAKE_HELPERS = """
import json, os

def discover(backend_identifier=None):
    return []

def send(instructions, printer_identifier=None, backend_identifier=None, blocking=True):
    with open(os.environ["FAKE_SEND_LOG"], "w") as f:
        json.dump([instructions.decode(), printer_identifier, backend_identifier], f)
    return json.loads(os.environ["FAKE_SEND_STATUS"])
"""

FAKE_BACKENDS = """
available_backends = ['linux_kernel', 'network']

def backend_factory(backend_name):
    raise NotImplementedError

def guess_backend(identifier):
    if identifier.startswith('tcp://'):
        return 'network'
    if identifier.startswith('/dev/usb/'):
        return 'linux_kernel'
    raise ValueError(identifier)
"""


FAKE_OUTPUT_HELPERS = """
def log_discovered_devices(available_devices):
    pass

def textual_description_discovered_devices(available_devices):
    return ''
"""


def run_print_script(tmp_path, status, printer=LP0):
    """ run brother_ql_print.py with a fake brother_ql package, send() returns status
    :return: returncode, stdout, [instructions, printer, backend] passed to send() """
    pkg = tmp_path / "fake" / "brother_ql"
    (pkg / "backends").mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "backends" / "__init__.py").write_text(textwrap.dedent(FAKE_BACKENDS))
    (pkg / "backends" / "helpers.py").write_text(textwrap.dedent(FAKE_HELPERS))
    (pkg / "output_helpers.py").write_text(textwrap.dedent(FAKE_OUTPUT_HELPERS))
    label = tmp_path / "label.bin"
    label.write_bytes(b"raster")
    log = tmp_path / "send.json"
    env = dict(os.environ, PYTHONPATH=str(tmp_path / "fake"), FAKE_SEND_LOG=str(log),
               FAKE_SEND_STATUS=json.dumps(status))
    p = subprocess.run([sys.executable, PRINT_SCRIPT, str(label), printer],
                       capture_output=True, text=True, env=env, cwd=str(tmp_path), timeout=60)
    sent = json.loads(log.read_text()) if log.exists() else None
    return p.returncode, p.stdout, sent


def status(outcome, did_print, errors=None):
    return {"instructions_sent": True, "outcome": outcome, "did_print": did_print,
            "ready_for_next_job": did_print,
            "printer_state": None if errors is None else {"errors": errors}}


def test_print_script_printed(tmp_path):
    rc, out, sent = run_print_script(tmp_path, status("printed", True, []))
    assert rc == 0
    assert sent == ["raster", LP0, "linux_kernel"]
    assert "outcome printed, did_print True" in out


@pytest.mark.parametrize("st, rc", [
    # the printer reported an error, like no media or cover open
    (status("error", False, ["No media when printing"]), hwdrv_module.PRINT_EXIT_ERROR),
    # "Printing completed" never arrived
    (status("sent", False), hwdrv_module.PRINT_EXIT_NOT_CONFIRMED),
])
def test_print_script_not_printed_fails(tmp_path, st, rc):
    """ [Unhappy] brother_ql_print.py exited 0, the label was reported as printed """
    assert run_print_script(tmp_path, st)[0] == rc


def test_print_script_network_backend_sent_is_ok(tmp_path):
    """ [Edge] the network backend can not read the status back, sent is all it reports """
    rc, _, sent = run_print_script(tmp_path, status("sent", False), printer="tcp://10.0.0.9")
    assert rc == 0
    assert sent[2] == "network"


def test_print_label_fails_when_print_step_fails(monkeypatch, tmp_path):
    """ _print_label() runs brother_ql_print.py and returns False on its exit code """
    cmds = []

    class FakePopen:
        def __init__(self, cmd, **kwargs):
            cmds.append(cmd)
            self.returncode = 0 if len(cmds) == 1 else hwdrv_module.PRINT_EXIT_NOT_CONFIRMED

        def communicate(self, timeout=None):
            return b"", b""

    monkeypatch.setattr(hwdrv_module.subprocess, "Popen", FakePopen)
    assert BrotherQL(0, LP0)._print_label(str(tmp_path / "label.png")) is False
    assert cmds[0][0].endswith(" > {}".format(tmp_path / "label.bin"))
    assert os.path.samefile(cmds[1][1], PRINT_SCRIPT)
    assert cmds[1][2:] == [str(tmp_path / "label.bin"), LP0]


@pytest.mark.parametrize("step", ["create", "print"])
def test_print_label_timeout_stops_helper(monkeypatch, tmp_path, step):
    """ [Unhappy] a helper that hangs (printer cover open) was left running, holding the
    printer, and printed its label later.  It is stopped with its children """
    pid_file = tmp_path / "child.pid"
    real_popen = subprocess.Popen
    procs = []

    class HangingPopen(real_popen):
        def __init__(self, cmd, **kwargs):
            hang = (len(procs) == 0) == (step == "create")
            # a shell with a child that hangs, like the create step's shell and python
            cmd = "sleep 60 & echo $! > {}; wait".format(pid_file) if hang else "true"
            kwargs["shell"] = True
            super().__init__(cmd, **kwargs)
            procs.append(self)

        def communicate(self, input=None, timeout=None):
            return super().communicate(input, None if timeout is None else min(timeout, 1))

    monkeypatch.setattr(hwdrv_module.subprocess, "Popen", HangingPopen)
    assert BrotherQL(0, LP0)._print_label(str(tmp_path / "label.png")) is False
    child = int(pid_file.read_text())
    assert procs[-1].poll() is not None
    assert not running(child)


@pytest.mark.parametrize("step", [1, 2], ids=["create", "print"])
def test_print_label_stopped_item_stops_helper(monkeypatch, tmp_path, step):
    """ [Unhappy] Prism forces an item to stop with a BaseException, after a timeout or an
    abort.  The helper was left running, and printed its label later """
    procs, stopped = [], []

    class FakePopen:
        def __init__(self, cmd, **kwargs):
            self.returncode = 0
            procs.append(self)

        def communicate(self, timeout=None):
            if len(procs) == step:
                raise test_item.TestItemStopped
            return b"", b""

    monkeypatch.setattr(hwdrv_module.subprocess, "Popen", FakePopen)
    monkeypatch.setattr(BrotherQL, "_stop", lambda self, proc: stopped.append(proc))
    with pytest.raises(test_item.TestItemStopped):
        BrotherQL(0, LP0)._print_label(str(tmp_path / "label.png"))
    assert len(procs) == step
    assert stopped == [procs[-1]]


def running(pid, wait_s=2.0):
    """ True if pid is still running after wait_s, a killed child is a zombie until
    init reaps it, which counts as stopped """
    end = time.monotonic() + wait_s
    while True:
        try:
            with open("/proc/{}/stat".format(pid)) as f:
                state = f.read().rsplit(")", 1)[1].split()[0]
        except (FileNotFoundError, ProcessLookupError):
            return False  # gone, also while it was read
        if state == "Z":
            return False
        if time.monotonic() > end:
            return True
        time.sleep(0.05)


# ---- brother_v0 example ------------------------------------------------------

def run_setup(monkeypatch, notices, devnodes, args, chan):
    """ discover printers into a SharedState, run BRTHR000_SETUP on chan,
    :return: record, printer selected by the test item """
    num, drivers = discover(monkeypatch, devnodes, args)
    ss = SharedState()
    ss.add_drivers(DRIVER_TYPE, drivers, shared=(num == 0))
    script = {"info": {}, "config": {}, "tests": []}
    con = prism_dev.ChanCon(chan, script, ss, "brother_v0.scr")
    con._item, con._options = {"id": "BRTHR000_SETUP", "enable": True}, {}
    t = brthr00xx(con, chan, ss)
    t.BRTHR000_SETUP()
    return con.record, t.printer


def test_example_uses_channel_printer(monkeypatch, notices):
    """ per channel printers, channel 1 gets the 2nd printer (was not found) """
    record, printer = run_setup(monkeypatch, notices, [LP0, LP1], None, chan=1)
    assert record.record_test_get_result() == ResultAPI.RECORD_RESULT_PASS
    assert printer.path == LP1


def test_example_uses_shared_printer(monkeypatch, notices):
    record, printer = run_setup(monkeypatch, notices, [LP0], {"shared": True}, chan=1)
    assert record.record_test_get_result() == ResultAPI.RECORD_RESULT_PASS
    assert printer.path == LP0


# ---- prism_dev shared driver check ---------------------------------------------

def test_prism_dev_shared_driver_without_objects_is_error(monkeypatch):
    """ [Unhappy] 0 channels (shared) with an empty list, Prism rejects it, so must prism_dev """
    class HWDriver:
        def discover_channels(self):
            return 0, "EMPTY", []

    module = types.ModuleType("fake_shared_empty")
    module.HWDriver = HWDriver
    monkeypatch.setitem(sys.modules, "fake_shared_empty", module)
    script = {"info": {}, "config": {"drivers": ["fake_shared_empty"]}, "tests": []}
    con = prism_dev.ChanCon(0, script, SharedState(), "shared_empty.scr")
    with pytest.raises(ValueError, match="no driver object"):
        con.run()
