"""Tests for the program and update items of the BOND_v0 and teensy4_v0 examples.

Run from the scripts repo root: python -m pytest tests
No Teensy is used, a shell script stands in for teensy_loader_cli.
"""
import ctypes
import logging
import re
import threading
import time
import types

import jstyleson
import pytest

from core.test_item import TestItemStopped
from public.prism.api import ResultAPI
from public.prism.scripts.example.BOND_v0 import bond_P00xx as bond_module
from public.prism.scripts.example.teensy4_v0 import teensy4_P00xx as teensy_module

EXAMPLE = "public/prism/scripts/example/"
MODULES = pytest.mark.parametrize("module, klass, loader", [
    (bond_module, bond_module.bond_P00xx, "BOND_TEENSY_CLI_LOADER_PATH"),
    (teensy_module, teensy_module.teensy4_P00xx, "TEENSY4_CLI_LOADER_PATH")])
LOADER_OK = "echo Programming; sleep 0.5; echo Booting; touch {done}"
LOADER_WAITS = "echo Waiting for Teensy device; exec sleep 30"


class FakeTeensy:
    def __init__(self):
        self.calls = []

    def reboot_to_bootloader(self):
        self.calls.append("reboot_to_bootloader")
        return {"success": True}

    def close(self):
        self.calls.append("close")


def make_item(monkeypatch, tmp_path, module, klass, loader, script):
    path = tmp_path / "loader.sh"
    path.write_text("#!/bin/sh\n" + script.format(done=tmp_path / "done"))
    path.chmod(0o755)
    monkeypatch.setattr(module, loader, str(path))
    for timeout in ("PROG_LOADER_TIMEOUT_S", "UPD_LOADER_TIMEOUT_S"):
        monkeypatch.setattr(module, timeout, 0.3 if script == LOADER_WAITS else 10)

    item = klass.__new__(klass)
    item.logger = logging.getLogger("test.loader")
    item.teensy = FakeTeensy()
    item.aborted = threading.Event()
    item.lock = threading.Lock()
    item.bullets, item.ended = [], []
    ctx = types.SimpleNamespace(item=types.SimpleNamespace(file="teensy4_server.ino.hex"))
    item.item_start = lambda: ctx
    item.item_end = lambda result=ResultAPI.RECORD_RESULT_PASS: item.ended.append(result)
    item.log_bullet = item.bullets.append
    item.shared_lock = lambda name: item.lock
    return item


@MODULES
@pytest.mark.parametrize("method", ["PROG020_program", "UPD010_update"])
def test_loader_without_bootloader_ends(monkeypatch, tmp_path, module, klass, loader, method):
    """[Unhappy] teensy_loader_cli -w waited forever, Prism can't interrupt it"""
    item = make_item(monkeypatch, tmp_path, module, klass, loader, LOADER_WAITS)
    start = time.monotonic()
    getattr(item, method)()
    assert time.monotonic() - start < 5
    assert item.ended == [ResultAPI.RECORD_RESULT_INTERNAL_ERROR]
    assert not item.lock.locked()


@MODULES
@pytest.mark.parametrize("method", ["PROG020_program", "UPD010_update"])
def test_loader_programs(monkeypatch, tmp_path, module, klass, loader, method):
    item = make_item(monkeypatch, tmp_path, module, klass, loader, LOADER_OK)
    getattr(item, method)()
    assert item.ended == [ResultAPI.RECORD_RESULT_PASS]


@MODULES
def test_update_stopped_while_waiting_for_its_turn(monkeypatch, tmp_path, module, klass, loader):
    """[Unhappy] Abort-All did not stop the boards waiting for the lock, they were programmed"""
    item = make_item(monkeypatch, tmp_path, module, klass, loader, LOADER_OK)
    item.aborted.set()
    with pytest.raises(TestItemStopped):
        item.UPD010_update()
    assert item.teensy.calls == []
    assert not item.lock.locked()


@MODULES
def test_forced_stop_does_not_kill_the_loader(monkeypatch, tmp_path, module, klass, loader):
    """[Edge] Prism forces a late item to stop, a board being programmed must be finished"""
    item = make_item(monkeypatch, tmp_path, module, klass, loader, LOADER_OK)

    def run():
        try:
            item.UPD010_update()
        except TestItemStopped:
            pass

    t = threading.Thread(target=run)
    t.start()
    time.sleep(0.25)  # the loader is programming
    ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(t.ident),
                                               ctypes.py_object(TestItemStopped))
    t.join(10)
    assert (tmp_path / "done").exists()


@pytest.mark.parametrize("script, item_id, module, needed", [
    ("BOND_v0/bond_progfresh_0.scr", "PROG020_program", bond_module, "PROG"),
    ("BOND_v0/bond_update_0.scr", "UPD010_update", bond_module, "UPD"),
    ("teensy4_v0/teensy4_ProgFresh_0.scr", "PROG020_program", teensy_module, "PROG"),
    ("teensy4_v0/teensy4_Update_0.scr", "UPD010_update", teensy_module, "UPD"),
])
def test_item_timeout_is_longer_than_the_loader(script, item_id, module, needed):
    with open(EXAMPLE + script) as f:
        text = re.sub(r",(\s*[\]}])", r"\1", jstyleson.dispose(f.read()))
    items = jstyleson.loads(text)["tests"][0]["items"]
    timeout = next(i["timeout"] for i in items if i["id"] == item_id)
    attempts = 1 if needed == "PROG" else 2
    assert timeout > attempts * getattr(module, needed + "_LOADER_TIMEOUT_S")
