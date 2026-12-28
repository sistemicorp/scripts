"""Tests that the A4401_BOND and teensy4 drivers never return the answer of another call.

Run from the scripts repo root: python -m pytest tests
No hardware is used.  The drivers and simple_rpc are the real ones, a pty with a small simpleRPC
server stands in for the Teensy.
"""
import ctypes
import json
import logging
import os
import pty
import select
import struct
import threading
import time

import pytest
from simple_rpc import simple_rpc

from public.prism.drivers.A4401_BOND import A4401_BOND as bond_module
from public.prism.drivers.A4401_BOND.A4401_BOND import A4401_BOND
from public.prism.drivers.teensy4 import Teensy4 as teensy_module
from public.prism.drivers.teensy4.Teensy4 import Teensy4

LIST_METHODS = 0xff
PROTOCOLS = [3, 4]  # major version, firmware before and after the move to protocol 4
METHODS = [("version", b""), ("unique_id", b""), ("reset", b""), ("write_gpio", b" h ?")]
ARGS_SIZE = {"write_gpio": struct.calcsize("<h?")}
DRIVERS = pytest.mark.parametrize("module, driver", [(bond_module, A4401_BOND),
                                                     (teensy_module, Teensy4)])


class Stopped(BaseException):
    """Stands in for core.test_item.TestItemStopped"""


class Server:
    """simpleRPC server on a pty, each answer holds the name of its method"""

    def __init__(self, protocol):
        self.protocol = protocol
        self.master, self.slave = pty.openpty()
        self.port = os.ttyname(self.slave)
        self.calls = []
        self.called = threading.Event()  # a call came in
        self.answer = threading.Event()  # cleared: answers wait for it
        self.answer.set()
        self.done = threading.Event()
        self.thread = threading.Thread(target=self.serve, daemon=True)

    def read(self, size):
        data = b""
        while len(data) < size and not self.done.is_set():
            if select.select([self.master], [], [], 0.05)[0]:
                data += os.read(self.master, size - len(data))
        return data

    def serve(self):
        while not self.done.is_set():
            request = self.read(1)
            if not request:
                return
            if request[0] == LIST_METHODS:
                lines = [b"s:%s;%s: test.\0" % (args, name.encode()) for name, args in METHODS]
                os.write(self.master, b"simpleRPC\0" + bytes([self.protocol, 0, 0]) + b"<H\0"
                         + b"".join(lines) + b"\0")
                continue
            name = METHODS[request[0]][0]
            self.read(ARGS_SIZE.get(name, 0))
            self.calls.append(name)
            self.called.set()
            self.answer.wait(10)
            os.write(self.master, json.dumps({"success": True, "method": name,
                                              "result": {}}).encode() + b"\0")

    def close(self):
        self.done.set()
        self.answer.set()
        self.thread.join(5)
        os.close(self.master)
        os.close(self.slave)


@pytest.fixture(params=PROTOCOLS, ids=lambda protocol: f"protocol{protocol}")
def server(monkeypatch, request):
    monkeypatch.setattr(simple_rpc, "sleep", lambda seconds: None)  # the wait after open
    s = Server(request.param)
    yield s
    s.close()


def connect(server, driver):
    server.thread.start()
    d = driver(server.port, loggerIn=logging.getLogger("test.sync"))
    assert d.connect()
    return d


def stop_call(server, call):
    """Run call in a thread and stop it as Prism does, before the server answers"""
    stopped = []

    def item():
        try:
            call()
        except Stopped:
            stopped.append(True)

    server.answer.clear()
    server.called.clear()
    t = threading.Thread(target=item)
    t.start()
    assert server.called.wait(5)
    time.sleep(0.1)  # the call waits in read()
    ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(t.ident),
                                               ctypes.py_object(Stopped))
    return t, stopped


@DRIVERS
def test_call_after_a_stopped_call_gets_its_own_answer(server, module, driver):
    """[Unhappy] every later call returned the answer of the call before it"""
    d = connect(server, driver)
    t, stopped = stop_call(server, d.unique_id)
    server.answer.set()
    t.join(5)
    assert stopped == [True]
    for name in ("reset", "version", "unique_id"):
        assert getattr(d, name)() == {"success": True, "method": name, "result": {}}
    d.close()


@DRIVERS
def test_stopped_call_without_an_answer_closes_the_port(server, monkeypatch, module, driver):
    """[Unhappy] its answer can still come later, no other call may read it"""
    monkeypatch.setattr(driver, "RPC_TIMEOUT_S", 0.6)
    monkeypatch.setattr(driver, "DROP_ANSWER_MIN_S", 0.1)
    d = connect(server, driver)
    # the item ended while the board still works on the call
    server.answer.clear()
    server.called.clear()
    monkeypatch.setattr(d.rpc, "_read", lambda fmt: (_ for _ in ()).throw(Stopped()))
    with pytest.raises(Stopped):
        d.unique_id()
    for _ in range(2):
        r = d.reset()
        assert r["success"] is False
        assert "closed after unique_id did not finish" in r["result"]["error"]
    assert "reset" not in server.calls


@DRIVERS
@pytest.mark.parametrize("pin", [70000, None, "text", float("inf")])
def test_bad_argument_does_not_lose_the_next_call(server, module, driver, pin):
    """[Unhappy] the board took the start of the next call, the reset, as the argument"""
    d = connect(server, driver)
    r = d.write_gpio(pin, True)
    assert r["success"] is False and r["result"]["error"]
    assert d.reset() == {"success": True, "method": "reset", "result": {}}
    assert d.write_gpio(5, True)["success"]
    assert server.calls == ["reset", "write_gpio"]
    d.close()


@DRIVERS
def test_connect_to_a_sketch_that_prints_all_the_time(server, monkeypatch, module, driver):
    """[Unhappy] each read got its byte in time, so loading the script never ended"""
    monkeypatch.setattr(module, "HANDSHAKE_S", 0.3)

    def print_text():
        while not server.done.wait(0.01):
            if select.select([], [server.master], [], 0)[1]:
                os.write(server.master, b"hello\r\n")

    server.thread = threading.Thread(target=print_text, daemon=True)
    server.thread.start()
    d = driver(server.port, loggerIn=logging.getLogger("test.sync"))
    start = time.monotonic()
    assert not d.connect()
    assert time.monotonic() - start < 3
    assert d.rpc is None
