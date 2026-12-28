"""Tests for serial ports in use by another script or program (A4401_BOND, teensy4 drivers).

Run from the scripts repo root: python -m pytest tests
No hardware is used.  The drivers and simple_rpc are the real ones, a pty with a small simpleRPC
server stands in for the Teensy.  Two opens in one process lock each other out like two processes.
"""
import json
import logging
import os
import pty
import threading

import pytest
from simple_rpc import simple_rpc

from public.prism.drivers.A4401_BOND import hwdrv_A4401_BOND as bond_hwdrv
from public.prism.drivers.A4401_BOND import hwdrv_A4401_BOND_update as update_hwdrv
from public.prism.drivers.A4401_BOND.A4401_BOND import A4401_BOND
from public.prism.drivers.common import list_serial
from public.prism.drivers.teensy4 import hwdrv_teensy4 as teensy_hwdrv
from public.prism.drivers.teensy4.Teensy4 import Teensy4

LIST_METHODS = 0xff
PROTOCOL = 4  # test_rpc_sync.py has the calls with protocol 3
SERVER_METHODS = ["version", "unique_id", "bond_config_get"]
SERVER_RESULT = {"version": "0.0.1", "unique_id": "uid", "name": "JIG1"}
IN_USE = "in use by another script or program"


def serve(master_fd):
    """simpleRPC server, every method in SERVER_METHODS answers SERVER_RESULT"""
    methods = b"".join(b"s:;%s: test.\0" % m.encode() for m in SERVER_METHODS)
    header = b"simpleRPC\0" + bytes([PROTOCOL, 0, 0]) + b"<H\0"
    answer = json.dumps({"success": True, "result": SERVER_RESULT}).encode() + b"\0"
    while True:
        try:
            request = os.read(master_fd, 1)
        except OSError:  # the test is done
            return
        os.write(master_fd, header + methods + b"\0" if request[0] == LIST_METHODS else answer)


@pytest.fixture
def make_port(monkeypatch):
    """Function that makes a serial port with a simpleRPC server, returns its name"""
    monkeypatch.setattr(simple_rpc, "sleep", lambda seconds: None)  # the wait after open
    fds = []

    def make():
        master_fd, slave_fd = pty.openpty()
        fds.extend([slave_fd, master_fd])
        threading.Thread(target=serve, args=(master_fd,), daemon=True).start()
        return os.ttyname(slave_fd)

    yield make
    for fd in fds:
        os.close(fd)


@pytest.fixture
def open_driver():
    """Function that makes a driver on a port, all are closed after the test"""
    drivers = []

    def make(cls, port):
        drivers.append(cls(port, loggerIn=logging.getLogger("test.exclusive")))
        return drivers[-1]

    yield make
    for driver in drivers:
        driver.close()


# ---- drivers ---------------------------------------------------------------------------------

@pytest.mark.parametrize("first_cls, second_cls", [
    (A4401_BOND, A4401_BOND), (Teensy4, Teensy4), (A4401_BOND, Teensy4), (Teensy4, A4401_BOND)])
def test_second_open_is_refused(make_port, open_driver, first_cls, second_cls):
    """[Unhappy] the second open worked, and both sides read each other's answers"""
    port = make_port()
    first, second = open_driver(first_cls, port), open_driver(second_cls, port)
    assert first.connect() and not first.port_in_use
    assert not second.connect()
    assert second.port_in_use and second.rpc is None
    assert first.version()["result"]["version"] == SERVER_RESULT["version"]  # not disturbed


@pytest.mark.parametrize("cls", [A4401_BOND, Teensy4])
def test_open_after_the_other_side_closes(make_port, open_driver, cls):
    """[Happy] close() frees the port, and port_in_use is cleared"""
    port = make_port()
    first, second = open_driver(cls, port), open_driver(cls, port)
    assert first.connect() and not second.connect()
    first.close()
    assert second.connect() and not second.port_in_use


@pytest.mark.parametrize("cls", [A4401_BOND, Teensy4])
@pytest.mark.parametrize("same_port", [True, False])
def test_reconnect_after_reboot(make_port, open_driver, cls, same_port):
    """[Edge] after a reboot or firmware update the driver opens its board again, the port
    name can be the same or another one"""
    port = make_port()
    driver = open_driver(cls, port)
    assert driver.connect()
    driver.close()
    driver.set_port(port if same_port else make_port())
    assert driver.connect() and driver.version()["success"]


@pytest.mark.parametrize("cls", [A4401_BOND, Teensy4])
def test_missing_port_is_not_in_use(make_port, open_driver, cls):
    """[Unhappy] any other open failure must not be reported as in use"""
    driver = open_driver(cls, "/dev/no_such_port")
    assert not driver.connect() and not driver.port_in_use


def test_serial_ports_skips_port_in_use(make_port, open_driver, monkeypatch):
    """[Edge] serial_ports() opens every port, it must leave one a driver has open alone"""
    used, free = make_port(), make_port()
    monkeypatch.setattr(list_serial.glob, "glob", lambda pattern: [used, free])
    assert open_driver(A4401_BOND, used).connect()
    assert list_serial.serial_ports() == [free]


# ---- discovery -------------------------------------------------------------------------------

HWDRVS = [
    (bond_hwdrv, {"hdr_def": "hdr._json", "name": "JIG2"}, "no BOND named JIG2 found"),
    (update_hwdrv, {"target": "JIG2"}, "no BOND named JIG2 found"),
    (update_hwdrv, {"name": "JIG2"}, "no BOND found"),
    (teensy_hwdrv, None, "no Teensy found"),
]


def discover(monkeypatch, module, args, ports):
    """Run discover_channels() with ports on USB, returns (number of channels, notices)"""
    notices = []
    monkeypatch.setattr(module, "teensy_ports", lambda: [(p, f"/usb1/{p}") for p in ports])
    monkeypatch.setattr(module, "pub_notice", lambda msg, **k: notices.append(msg))
    num, _, drivers = module.HWDriver().discover_channels(args)
    for driver in drivers:
        driver["close"]()
    return num, notices


@pytest.mark.parametrize("module, args, not_found", HWDRVS)
def test_hwdrv_notice_says_in_use(make_port, open_driver, monkeypatch, module, args, not_found):
    """[Unhappy] the only Teensy is in use, the notice must not only say it was not found"""
    port = make_port()
    assert open_driver(A4401_BOND, port).connect()
    num, notices = discover(monkeypatch, module, args, [port])
    assert num == -1
    assert len(notices) == 1
    assert notices[0].endswith(f"{not_found}, {IN_USE}: {port}")


@pytest.mark.parametrize("module, args, not_found", HWDRVS)
def test_hwdrv_notice_without_hardware(monkeypatch, module, args, not_found):
    """[Edge] nothing on USB, the notice does not say in use"""
    num, notices = discover(monkeypatch, module, args, [])
    assert num == -1
    assert len(notices) == 1 and notices[0].endswith(not_found)


def test_hwdrv_uses_the_free_port(make_port, open_driver, monkeypatch, caplog):
    """[Edge] one BOND in use, one free: the free one is used, the skipped one is only logged"""
    used, free = make_port(), make_port()
    assert open_driver(A4401_BOND, used).connect()
    caplog.set_level(logging.INFO)
    num, notices = discover(monkeypatch, update_hwdrv, {"target": "JIG1"}, [used, free])
    assert num == 1
    assert not any("in use" in n for n in notices)
    assert f"skipped {used}, it is in use" in caplog.text


def test_hwdrv_notice_lists_other_names_and_ports_in_use(make_port, open_driver, monkeypatch):
    """[Unhappy] JIG2 is wanted: one port is in use, the other is the BOND named JIG1"""
    used, free = make_port(), make_port()
    assert open_driver(A4401_BOND, used).connect()
    num, notices = discover(monkeypatch, update_hwdrv, {"target": "JIG2"}, [used, free])
    assert num == -1
    assert notices[0].endswith(f"found BONDs named JIG1, {IN_USE}: {used}")
