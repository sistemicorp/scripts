"""Tests for the example scripts in public/prism/scripts/example (BOND_v0, teensy4_v0, prod_v0,
brother_v0, dso_v0, headless_v0, nRF52833-DK), and the fake driver they use.

Run from the scripts repo root: python -m pytest tests
No hardware is used, the BOND/Teensy driver objects and udev are replaced with fakes.
"""
import importlib
import logging
import re
import subprocess
import sys
import threading
import types

import jstyleson
import pytest

from core.shared_state import SharedState
from core.test_item import TestItemStopped as ItemStopped  # pytest collects the name Test...
from prism_dev import attrdict
from public.prism.api import ResultAPI
from public.prism.ResultBaseKeysV1 import ResultBaseKeysV1
from public.prism.drivers.fake.Fake import Fake
from public.prism.drivers.nrfprog.NRFProg import NRFProg
from public.prism.scripts.example.BOND_v0 import bond_P00xx as bond_example
from public.prism.scripts.example.brother_v0.brthr00xx import brthr00xx
from public.prism.scripts.example.dso_v0.pydso import pydso
from public.prism.scripts.example.headless_v0.tst_cmd import tst_cmd
from public.prism.scripts.example.prod_v0.tst00xx import tst00xx
from public.prism.scripts.example.prod_v0.tstGitHubCIxx import tstGitHubCIxx
from public.prism.scripts.example.teensy4_v0 import teensy4_P00xx as teensy4_example

# the folder name has a -, which an import statement does not take
nrf_example = importlib.import_module("public.prism.scripts.example.nRF52833-DK.prog_P00xx")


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
    item.chan, item.shared_state = 0, SharedState()
    item.aborted = threading.Event()  # set when the item timed out or was aborted
    ctx = types.SimpleNamespace(item=attrdict(item_args), record=make_record())
    item.item_start = lambda: ctx
    item.item_end = lambda result=None: item.ended.append(result)
    item.log_bullet = item.bullets.append
    item.expect = lambda response: response
    item.sleep = lambda seconds: True
    return item


def stopped_while_it_waits(item, item_id, lock_name):
    """Run the item while another channel holds the lock, stop it, then release the lock
    :return: True if check_abort() ended the item
    """
    ended = []

    def run():
        try:
            getattr(item, item_id)()
        except ItemStopped:
            ended.append(True)

    thread = threading.Thread(target=run)
    with item.shared_lock(lock_name):
        thread.start()
        thread.join(timeout=0.3)
        assert thread.is_alive()  # it waits for the lock
        item.aborted.set()
    thread.join(timeout=10)
    return ended == [True]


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


# ---- prod_v0 BLE example ---------------------------------------------------------------------

def load_script(script_file):
    with open("public/prism/scripts/example/" + script_file) as f:
        return jstyleson.load(f)


def item_timeout(script_file, item_id):
    items = {i["id"]: i for t in load_script(script_file)["tests"] for i in t["items"]}
    return items[item_id].get("timeout", ResultAPI.TESTITEM_TIMEOUT)


def test_prod_ble_item_timeout_covers_the_poll():
    """[Unhappy] TST010_ble polls for up to 20 s, the default item timeout is shorter"""
    assert item_timeout("prod_v0/prod_ble.scr", "TST010_ble") > 20


# ---- brother_v0 and nRF52833-DK ---------------------------------------------------------------

@pytest.mark.parametrize("script_file, item_id, driver_sec", [
    ("brother_v0/brother_v0.scr", "BRTHR010_print_ruid", 30 + 30),  # create, then print
    ("nRF52833-DK/prog_0.scr", "PROG010_program", NRFProg.TIMEOUT_S),
])
def test_item_timeout_covers_the_driver_timeout(script_file, item_id, driver_sec):
    """[Unhappy] the default item timeout ended the item before the driver could report why"""
    assert item_timeout(script_file, item_id) > driver_sec


class FakePrinter:
    """BrotherQL stand-in, on_print is called for each label"""

    def __init__(self, path, on_print):
        self.path, self.on_print = path, on_print

    def print_ruid_barcode(self, ruid, chan=0):
        self.on_print()
        return True


@pytest.mark.parametrize("other_path, in_turn", [
    ("/dev/usb/lp0", True),   # [Unhappy] the 2nd script opened the printer in use, and failed
    ("/dev/usb/lp1", False),  # one printer per channel, the labels print at the same time
])
def test_brother_scripts_print_in_turn_on_one_printer(other_path, in_turn):
    """each loaded script has a driver object of its own, for the same printer"""
    other_printed, printed_meanwhile = threading.Event(), []
    other = make_item(brthr00xx)
    other.chan = 1
    other.printer = FakePrinter(other_path, other_printed.set)
    thread = threading.Thread(target=other.BRTHR010_print_ruid)

    def on_print():
        thread.start()
        printed_meanwhile.append(other_printed.wait(timeout=0.5 if in_turn else 10))

    item = make_item(brthr00xx)
    item.printer = FakePrinter("/dev/usb/lp0", on_print)
    other.shared_state = item.shared_state
    item.BRTHR010_print_ruid()
    thread.join(timeout=10)
    assert printed_meanwhile == [not in_turn]
    assert other_printed.is_set()
    assert item.ended == other.ended == [None]


def test_brother_item_stopped_while_it_waits_prints_no_label():
    """[Unhappy] the label of its unit would go on the next one"""
    labels = []
    item = make_item(brthr00xx)
    item.printer = FakePrinter("/dev/usb/lp0", lambda: labels.append(1))
    stopped = stopped_while_it_waits(item, "BRTHR010_print_ruid", "Brother_QL./dev/usb/lp0")
    assert labels == [] and stopped
    item.aborted.clear()
    item.BRTHR010_print_ruid()  # the lock was released
    assert labels == [1]


def test_nrf_setup_records_the_probe():
    """[Unhappy] the J-Link serial number was only shown, not in the record"""
    item = make_item(nrf_example.prog_P00xx, target="nrf52")
    targets = []
    hwdrv = types.SimpleNamespace(set_target=targets.append)
    item.shared_state.add_drivers(nrf_example.DRIVER_TYPE,
                                  [{"id": 0, "unique_id": "682000123", "hwdrv": hwdrv}])
    item.PROG000_SETUP()
    measurement = item.item_start().record._item["measurements"][0]
    assert measurement["name"].endswith(".jlink_sn")
    assert measurement["value"] == "682000123"
    assert targets == ["nrf52"] and item.ended == [None]


# ---- dso_v0 ------------------------------------------------------------------------------------

def test_dso_auto_meas_logs_the_frequency(caplog):
    """[Unhappy] the log had the duty cycle as the frequency"""
    caplog.set_level(logging.INFO)
    replies = {"VPP": "3.3", "DUTYcycle": "50.0", "FREQ": "1000.0"}
    item = make_item(pydso)
    item.dso = types.SimpleNamespace(
        write=lambda command: None,
        query=lambda command: replies[re.match(r":MEASure:(\w+)\?", command).group(1)])
    item.dso_ch, item.dso_lock = 1, "dso"
    item.PYDSO020_auto_meas()
    assert "DC: 50.0" in caplog.messages and "FREQ: 1000.0" in caplog.messages
    assert item.ended == [None]


@pytest.mark.parametrize("item_id", ["PYDSO010_set_chan", "PYDSO020_auto_meas"])
def test_dso_item_stopped_while_it_waits_leaves_the_scope(item_id):
    """[Unhappy] it reset the shared scope and measured, for a result that is not used, and
    the other channels waited longer for the scope"""
    commands = []
    item = make_item(pydso)
    item.dso = types.SimpleNamespace(write=commands.append,
                                     query=lambda command: commands.append(command) or "1.0")
    item.dso_ch, item.dso_lock = 1, "dso"
    stopped = stopped_while_it_waits(item, item_id, "dso")
    assert commands == [] and stopped


# ---- headless_v0 -------------------------------------------------------------------------------

def test_headless_docstring_has_the_command_of_the_script():
    """[Unhappy] the docstring had a path that does not exist in the folder Prism runs in, a
    copy of it failed every unit"""
    doc = re.search(r"{.*}", tst_cmd.TST000_run_tool.__doc__, re.DOTALL).group(0)
    items = load_script("headless_v0/headless_0.scr")["tests"][0]["items"]
    assert jstyleson.loads(doc)["cmd"] == items[0]["cmd"]


# ---- prod_v0 and the fake driver --------------------------------------------------------------

def test_prod_github_ci_logs_with_its_own_name():
    """[Unhappy] its log lines had the name of another example, tst00xx"""
    assert tstGitHubCIxx(None, 0, SharedState()).logger.name == "tstGitHubCIxx.0"


@pytest.mark.parametrize("result, wav", [
    (ResultAPI.RECORD_RESULT_PASS, "car_chirp_x.wav"),
    (ResultAPI.RECORD_RESULT_FAIL, "warning_horn.wav"),  # [Unhappy] played the pass sound
])
def test_prod_teardown_sound(monkeypatch, result, wav):
    played = []
    monkeypatch.setattr(Fake, "_play_wav", lambda self, wav_path: played.append(str(wav_path)))
    item = make_item(tst00xx)
    item.hw_fake = Fake()
    record = types.SimpleNamespace(record_meta_get_result=lambda: result)
    item.item_start = lambda: types.SimpleNamespace(record=record)
    item.TST990_TEARDOWN()
    assert len(played) == 1 and played[0].endswith(wav)
    assert item.ended == [None]


@pytest.mark.parametrize("result", [ResultAPI.RECORD_RESULT_PASS, ResultAPI.RECORD_RESULT_FAIL])
def test_prod_blob_uses_the_measurement_result(result):
    """[Unhappy] a waveform outside the template was logged as FAIL and the item passed"""
    item = make_item(tst00xx)
    record = types.SimpleNamespace(blob=lambda *a: (True, ""),
                                   measurement=lambda *a: (True, result, "bullet"))
    item.item_start = lambda: types.SimpleNamespace(record=record)
    item.TST120_blob_xy()
    assert item.ended == [result]


@pytest.mark.parametrize("item_args, options, seconds", [
    ({"timeout": 20}, {}, 20),  # [Unhappy] the prompt ended after its own default, 10 s
    ({}, {"timeout": 30}, 30),  # the timeout of all items of the module
    ({"timeout": 20}, {"timeout": 30}, 20),
    ({}, {}, ResultAPI.TESTITEM_TIMEOUT),
])
def test_prod_prompts_use_the_item_timeout(item_args, options, seconds):
    item = make_item(tst00xx)
    ctx = types.SimpleNamespace(item=attrdict(item_args), options=attrdict(options),
                                record=make_record())
    item.item_start = lambda: ctx
    timeouts = []

    def prompt(*args, timeout=10):
        timeouts.append(timeout)
        return {"success": False, "err": "Timeout"}

    item.input_button = item.input_textbox = prompt
    item.TST040_buttons()
    item.TST090_text_input()
    assert timeouts == [seconds, seconds]
    assert item.ended == [ResultAPI.RECORD_RESULT_FAIL] * 2


@pytest.mark.parametrize("item_args, fail_msg", [
    # [Unhappy] the message in the script was not used
    ({"fail": [{"fid": "TST010-1", "msg": "R1"}]}, {"fid": "TST010-1", "msg": "R1"}),
    ({}, {}),  # [Edge] "fail" is optional, prod_0.scr and prod_1.scr have none
])
def test_prod_meas_fail_message(item_args, fail_msg):
    item = make_item(tst00xx, min=0, max=10, **item_args)
    item.hw_fake = types.SimpleNamespace(adc_read=lambda: 10.5)
    item.TST010_meas()
    assert item.ended == [ResultAPI.RECORD_RESULT_FAIL]
    assert item.item_start().record._item["fail_msg"] == fail_msg


@pytest.mark.parametrize("script_file", ["prod_1.scr", "prod_2.scr"])
def test_prod_subs(script_file):
    """[Unhappy] prod_2.scr took any lot with five digits in it, and had a location of its own"""
    subs = load_script("prod_v0/" + script_file)["subs"]
    assert re.search(subs["Lot"]["regex"], "95035")
    for bad in ("9503", "950351", "xx95035", "95035 "):
        assert not re.search(subs["Lot"]["regex"], bad), bad
    assert subs["Loc"]["choices"] == ["canada/ontario/milton", "us/newyork/buffalo"]


def test_fake_sound_ends_before_the_item_timeout(monkeypatch):
    """[Unhappy] an aplay that hangs ended the teardown of a good unit as TIMEOUT"""
    timeouts = []

    def run(cmd, timeout=None, **kwargs):
        timeouts.append(timeout)
        raise subprocess.TimeoutExpired(cmd, timeout)

    monkeypatch.setattr(subprocess, "run", run)
    fake = Fake()
    fake._aplay_bin = "aplay"
    fake.play_sound(True)
    assert len(timeouts) == 1 and timeouts[0] < ResultAPI.TESTITEM_TIMEOUT


def test_fake_cli_without_command_shows_usage():
    """[Unhappy] it ended in a NameError"""
    p = subprocess.run([sys.executable, "fake_cli.py"], cwd="public/prism/drivers/fake",
                       capture_output=True, text=True, timeout=30)
    assert p.returncode == 2
    assert "usage:" in p.stderr
