"""Tests for the example scripts in public/prism/scripts/example (BOND_v0, teensy4_v0, prod_v0).

Run from the scripts repo root: python -m pytest tests
No hardware is used, the BOND/Teensy driver objects and udev are replaced with fakes.
"""
import logging
import re
import types

import jstyleson
import pytest

from public.prism.api import ResultAPI
from public.prism.ResultBaseKeysV1 import ResultBaseKeysV1
from public.prism.drivers.fake.Fake import Fake
from public.prism.scripts.example.BOND_v0 import bond_P00xx as bond_example
from public.prism.scripts.example.prod_v0 import tst00xx as prod_example
from public.prism.scripts.example.teensy4_v0 import teensy4_P00xx as teensy4_example


def make_record():
    r = ResultBaseKeysV1(0, script_filename="test.scr")
    r._item = {"name": "bond_P00xx.BOND000", "measurements": [], "fail_msg": {}}
    return r


def make_item(cls, teensy=None, **item_args):
    """Test item without Prism: item_start() returns a ctx with a real result record"""
    item = cls.__new__(cls)
    item.logger = logging.getLogger("test.example")
    item.teensy = teensy
    item.bullets, item.ended = [], []
    ctx = types.SimpleNamespace(item=types.SimpleNamespace(**item_args), record=make_record())
    item.item_start = lambda: ctx
    item.item_end = lambda result=None: item.ended.append(result)
    item.log_bullet = item.bullets.append
    item.expect = lambda response: response
    item.sleep = lambda seconds: True
    return item


# ---- teensy4_v0: find the Teensy again after the update ---------------------------------------

def test_teensy4_update_finds_port_on_same_usb_device(monkeypatch):
    """[Unhappy] the old matcher compared paths char by char: a neighbour port could win, and
    a tty device path shorter than the cached one (ttyACM10 -> ttyACM9) raised IndexError"""
    before = "/devices/pci0/usb1/1-2/1-2.4/1-2.4:1.0/tty/ttyACM10"
    after = [("/dev/ttyACM3", "/devices/pci0/usb1/1-2/1-2.3/1-2.3:1.0/tty/ttyACM3"),
             ("/dev/ttyACM9", "/devices/pci0/usb1/1-2/1-2.4/1-2.4:1.0/tty/ttyACM9"),
             ("/dev/ttyACM4", "/devices/x")]
    monkeypatch.setattr(teensy4_example, "teensy_ports", lambda: after)
    cls = teensy4_example.teensy4_P00xx
    item = cls.__new__(cls)  # no cached path: the ref_path argument must be used
    item.logger = logging.getLogger("test.teensy4")
    assert item._find_matching_ttyACM_from_usb_path(before) == "/dev/ttyACM9"


def test_teensy4_update_no_match_is_none(monkeypatch):
    """[Unhappy] only other ports on the same hub: no port, not the longest common prefix"""
    before = "/devices/pci0/usb1/1-2/1-2.4/1-2.4:1.0/tty/ttyACM0"
    after = [("/dev/ttyACM1", "/devices/pci0/usb1/1-2/1-2.1/1-2.1:1.0/tty/ttyACM1"),
             ("/dev/ttyACM2", "/devices/pci0/usb1/1-2/1-2.4/1-2.4.1/1-2.4.1:1.0/tty/ttyACM2")]
    monkeypatch.setattr(teensy4_example, "teensy_ports", lambda: after)
    cls = teensy4_example.teensy4_P00xx
    item = cls.__new__(cls)
    item.logger = logging.getLogger("test.teensy4")
    assert item._find_matching_ttyACM_from_usb_path(before) is None
    monkeypatch.setattr(teensy4_example, "teensy_ports", lambda: [])
    assert item._find_matching_ttyACM_from_usb_path(before) is None


# ---- teensy4_v0: no port is left open, an open port is locked ---------------------------------

class FakeTeensy:
    """Teensy4 driver stand-in, init fails on port 'bad'"""

    def __init__(self, port, loggerIn=None):
        self.port = port
        self.is_open = False

    def set_port(self, port):
        self.port = port

    def init(self):
        self.is_open = True  # a failed init can leave the port open
        return self.port != "bad"

    def close(self):
        self.is_open = False

    def unique_id(self):
        return {"success": True, "result": {"unique_id": "uid"}}

    def version(self):
        return {"success": True, "result": {"version": "0.1.0"}}


def test_teensy4_update_reconnects_with_the_driver_instance(monkeypatch):
    """[Unhappy] a second Teensy4 instance was made, Prism only closes the driver's instance,
    so the port stayed locked and the next script could not use the Teensy"""
    usb_path = "/devices/usb1/1-2/1-2:1.0/tty/ttyACM"
    monkeypatch.setattr(teensy4_example, "teensy_ports", lambda: [("/dev/ttyACM1", usb_path + "1")])
    driver = FakeTeensy("/dev/ttyACM0")
    item = make_item(teensy4_example.teensy4_P00xx, driver, delay=0)
    item._teensy_usb_path = usb_path + "0"
    item.UPD020_verify()
    assert item.ended == [None]
    assert item.teensy is driver and driver.port == "/dev/ttyACM1" and driver.is_open


@pytest.mark.parametrize("port, ended", [
    ("/dev/ttyACM0", None),
    ("bad", ResultAPI.RECORD_RESULT_INTERNAL_ERROR),  # [Unhappy] the port was left open
])
def test_teensy4_prog_verify_closes_the_port(monkeypatch, port, ended):
    monkeypatch.setattr(teensy4_example, "teensy_ports", lambda: [(port, "/usb1")])
    monkeypatch.setattr(teensy4_example, "Teensy4", FakeTeensy)
    item = make_item(teensy4_example.teensy4_P00xx, None, delay=0)
    item.PROG030_verify()
    assert item.ended == [ended]
    assert not item.teensy.is_open


def test_teensy4_prog_teardown():
    """[Edge] the teardown closes a port left open by a failed item, or has nothing to close"""
    driver = FakeTeensy("/dev/ttyACM0")
    driver.init()
    for teensy in (driver, None):
        item = make_item(teensy4_example.teensy4_P00xx, teensy)
        item.PROG990_TEARDOWN()
        assert item.ended == [None]
    assert not driver.is_open


# ---- BOND_v0 self test: VBAT/VDUT with the self test load -------------------------------------

class FakeSelftestBond:
    """BOND driver stand-in, the read returns the JSON numbers given"""

    def __init__(self, v, ima):
        self.read = {"v": v, "ima": ima}
        self.calls = []

    def __getattr__(self, method):
        def call(*args):
            self.calls.append((method,) + args)
            result = dict(self.read) if method in ("vbat_read", "vdut_read") else {}
            return {"success": True, "method": method, "result": result}
        return call


@pytest.mark.parametrize("method", ["BOND050_vbat_check", "BOND060_vdut_check"])
@pytest.mark.parametrize("v, ima, expected", [
    (3.0, 15, ResultAPI.RECORD_RESULT_PASS),  # [Edge] whole number in range
    (3.0, 15.2, ResultAPI.RECORD_RESULT_PASS),
    (3.0, 0, ResultAPI.RECORD_RESULT_FAIL),   # [Unhappy] was INTERNAL_ERROR
    (3, 15, ResultAPI.RECORD_RESULT_PASS),    # [Edge] whole number volts
])
def test_bond_selftest_whole_number_reading(method, v, ima, expected):
    """[Unhappy] JSON sends a whole-number reading as an int, which the float limits rejected
    as INTERNAL_ERROR, a 0 mA reading (no load current) must be a FAIL"""
    teensy = FakeSelftestBond(v, ima)
    item = make_item(bond_example.bond_P00xx, teensy, voltage_mv=3000)
    getattr(item, method)()
    assert item.ended == [[ResultAPI.RECORD_RESULT_PASS, expected]]


# ---- BOND_v0 teardown ------------------------------------------------------------------------

def test_bond_teardown_resets_bond():
    """[Happy] the teardown returns BOND to the DUT safe state with reset(), which also
    sets the header DACs and GPOs idle, not only the power switches"""
    teensy = FakeSelftestBond(0.0, 0.0)
    item = make_item(bond_example.bond_P00xx, teensy)
    item.BOND990_TEARDOWN()
    assert teensy.calls == [("reset",)]
    assert item.ended == [None]


def test_bond_teardown_without_bond():
    """[Unhappy] BOND000_SETUP did not find a BOND: the teardown still ends the item"""
    item = make_item(bond_example.bond_P00xx, None)
    item.BOND990_TEARDOWN()
    assert item.ended == [None]


# ---- prod_v0 -----------------------------------------------------------------------------------

@pytest.mark.parametrize("result, sound", [
    (ResultAPI.RECORD_RESULT_PASS, "pass.wav"),
    (ResultAPI.RECORD_RESULT_FAIL, "fail.wav"),  # [Unhappy] played the pass sound
])
def test_prod_teardown_sound(result, sound):
    fake = Fake.__new__(Fake)
    fake.sound_pass_path, fake.sound_fail_path = "pass.wav", "fail.wav"
    played = []
    fake._play_wav = played.append
    item = make_item(prod_example.tst00xx)
    item.hw_fake = fake
    item.item_start().record.record_meta_get_result = lambda: result
    item.TST990_TEARDOWN()
    assert played == [sound]
    assert item.ended == [None]


@pytest.mark.parametrize("result", [
    ResultAPI.RECORD_RESULT_PASS,
    ResultAPI.RECORD_RESULT_FAIL,            # [Unhappy] the item passed
    ResultAPI.RECORD_RESULT_INTERNAL_ERROR,
])
def test_prod_blob_xy_ends_with_the_measurement_result(result):
    pytest.importorskip("numpy")
    item = make_item(prod_example.tst00xx)
    success = result != ResultAPI.RECORD_RESULT_INTERNAL_ERROR
    record = types.SimpleNamespace(blob=lambda name, blob: (True, ""),
                                   measurement=lambda *args: (success, result, "bullet"))
    item.item_start().record = record
    item.TST120_blob_xy()
    assert item.ended == [result]


@pytest.mark.parametrize("lot, accepted", [
    ("95035", True),
    ("950351", False),  # [Unhappy] was accepted
    ("9503", False),
])
def test_prod_2_lot_is_five_digits(lot, accepted):
    with open("public/prism/scripts/example/prod_v0/prod_2.scr") as f:
        regex = jstyleson.load(f)["subs"]["Lot"]["regex"]
    assert bool(re.match(regex, lot)) == accepted


# ---- prod_v0 BLE example ---------------------------------------------------------------------

def test_prod_ble_item_timeout_covers_the_poll():
    """[Unhappy] TST010_ble polls for up to 20 s, the default item timeout is shorter"""
    with open("public/prism/scripts/example/prod_v0/prod_ble.scr") as f:
        script = jstyleson.load(f)
    items = {i["id"]: i for t in script["tests"] for i in t["items"]}
    assert items["TST010_ble"].get("timeout", ResultAPI.TESTITEM_TIMEOUT) > 20
