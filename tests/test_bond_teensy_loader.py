"""Tests for the programming and update items, and the operator prompts, of the BOND_v0 and
teensy4_v0 example scripts.

Run from the scripts repo root: python -m pytest tests
No hardware is used, teensy_loader_cli and lsusb are replaced with fakes.
"""
import contextlib
import glob
import logging
import os
import re
import subprocess
import threading
import types

import jstyleson
import pytest

from core.shared_state import SharedState
from core.test_item import TestItemStopped as ItemStopped  # pytest collects the name Test...
from prism_dev import attrdict
from public.prism.api import ResultAPI
from public.prism.drivers.teensy4 import hwdrv_teensy4_update
from public.prism.scripts.example.BOND_v0 import bond_P00xx as bond_example
from public.prism.scripts.example.teensy4_v0 import teensy4_P00xx as teensy4_example
from public.prism.scripts.example.teensy4_v0.teensy400xx import teensy400xx

EXAMPLES = "public/prism/scripts/example/"
HEX = "teensy4_server.ino.hex"
LOADER_OK = "Found HalfKay Bootloader\nProgramming....\nBooting\n"

BOND = (bond_example, bond_example.bond_P00xx)
TEENSY4 = (teensy4_example, teensy4_example.teensy4_P00xx)
BOTH = pytest.mark.parametrize("module, cls", [BOND, TEENSY4], ids=["BOND_v0", "teensy4_v0"])


class FakeTeensy:
    """The driver, no init(): it refuses a board that runs another firmware version"""

    rebooted = False

    def reboot_to_bootloader(self):
        self.rebooted = True
        return {"success": True, "result": {}}

    def close(self):
        pass


class FakeRecord:
    def __init__(self):
        self.measurements = {}

    def measurement(self, name, value, unit, min=None, max=None):
        self.measurements[name] = value
        return True, ResultAPI.RECORD_RESULT_PASS, f"{name} {value}"


def make_item(cls, **item_args):
    item = cls.__new__(cls)
    item.logger = logging.getLogger("test.loader")
    item.chan = 0
    item.aborted = threading.Event()  # set when the item timed out or was aborted
    item.teensy = FakeTeensy()
    item.bullets, item.ended = [], []
    item.record = FakeRecord()
    ctx = types.SimpleNamespace(item=types.SimpleNamespace(**item_args), record=item.record)
    item.item_start = lambda: ctx
    item.item_end = lambda result=None: item.ended.append(result)
    item.log_bullet = item.bullets.append
    item.expect = lambda response: response
    item.sleep = lambda seconds: True
    lock = threading.Lock()
    item.shared_lock = lambda name: lock
    item.lock = lock
    return item


@pytest.fixture
def loader(monkeypatch):
    """teensy_loader_cli, each run takes the next of outputs, None waits until the timeout"""
    fake = types.SimpleNamespace(outputs=[], timeouts=[], on_run=lambda: None)

    def run(cmd, stdout=None, stderr=None, text=False, timeout=None):
        fake.timeouts.append(timeout)
        fake.on_run()
        output = fake.outputs.pop(0)
        if output is None:
            assert timeout, "teensy_loader_cli -w waits forever"
            raise subprocess.TimeoutExpired(cmd, timeout, output=b"Waiting for Teensy device...")
        return subprocess.CompletedProcess(cmd, 0, output if text else output.encode(), "")

    monkeypatch.setattr(subprocess, "run", run)
    return fake


@BOTH
def test_program_without_bootloader_fails(loader, module, cls):
    """[Unhappy] the loader waited forever for the button, and held the channel and the lock"""
    loader.outputs = [None]
    item = make_item(cls, file=HEX)
    item.PROG020_program()
    assert item.ended == [ResultAPI.RECORD_RESULT_INTERNAL_ERROR]
    assert "press the program button" in item.bullets[-1]
    assert not item.lock.locked()


@BOTH
def test_program_passes(loader, module, cls):
    loader.outputs = [LOADER_OK]
    item = make_item(cls, file=HEX)
    item.PROG020_program()
    assert item.ended == [None]


@BOTH
@pytest.mark.parametrize("outputs, result", [
    ([LOADER_OK], None),
    ([None, LOADER_OK], None),
    (["error writing to Teensy", LOADER_OK], None),
    ([None, None], ResultAPI.RECORD_RESULT_INTERNAL_ERROR),  # [Unhappy] waited forever
])
def test_update_attempts(loader, module, cls, outputs, result):
    """a loader that waits too long is stopped, and tried once more"""
    loader.outputs = list(outputs)
    item = make_item(cls, file=HEX)
    item.UPD010_update()
    assert item.ended == [result]
    assert loader.outputs == [] and not item.lock.locked()


@BOTH
def test_update_aborted_while_other_boards_update(loader, module, cls):
    """[Unhappy] after Abort All, or the item timeout, the next board in the queue was still
    rebooted to its bootloader and programmed"""
    item = make_item(cls, file=HEX)

    @contextlib.contextmanager
    def lock_after_abort(name):
        item.aborted.set()
        with item.lock:
            yield

    item.shared_lock = lock_after_abort
    with pytest.raises(ItemStopped):
        item.UPD010_update()
    assert not item.teensy.rebooted and loader.timeouts == []
    assert not item.lock.locked()


@BOTH
def test_update_aborted_is_not_tried_again(loader, module, cls):
    """[Unhappy] aborted in the first attempt, the loader was started once more"""
    loader.outputs = [None, LOADER_OK]
    item = make_item(cls, file=HEX)
    loader.on_run = item.aborted.set
    with pytest.raises(ItemStopped):
        item.UPD010_update()
    assert loader.outputs == [LOADER_OK]
    assert not item.lock.locked()


@BOTH
def test_update_aborted_after_a_failed_write_is_tried_again(loader, module, cls):
    """[Unhappy] a failed write leaves the board without firmware, the second attempt was not
    started when the item was aborted during the first"""
    loader.outputs = ["error writing to Teensy", LOADER_OK]
    item = make_item(cls, file=HEX)
    loader.on_run = item.aborted.set
    item.UPD010_update()
    assert loader.outputs == [] and item.ended == [None]
    assert not item.lock.locked()


@BOTH
def test_update_aborted_during_the_reboot_still_programs(loader, module, cls):
    """[Unhappy] a board in its bootloader has no serial port, it stayed there when the item was
    aborted during the reboot, and the update script did not find it again"""
    loader.outputs = [LOADER_OK]
    item = make_item(cls, file=HEX)

    def reboot():
        item.aborted.set()
        return {"success": True, "result": {}}

    item.teensy.reboot_to_bootloader = reboot
    item.UPD010_update()
    assert loader.outputs == [] and item.ended == [None]
    assert not item.lock.locked()


@pytest.mark.parametrize("module, cls, name", [
    (*BOND, "PROG030_connect"), (*TEENSY4, "PROG030_verify"), (*TEENSY4, "UPD020_verify")])
def test_connect_aborted_while_the_board_boots(monkeypatch, module, cls, name):
    """[Unhappy] sleep() returns early on an abort, the item then connected to a board that is
    still booting, and waited for its answer"""
    item = make_item(cls, delay=24)
    item._teensy_usb_path = "/devices/usb1/1-2/1-2:1.0/tty/ttyACM0"
    item.aborted.set()
    monkeypatch.setattr(module, "teensy_ports", lambda: pytest.fail("not stopped"))
    with pytest.raises(ItemStopped):
        getattr(item, name)()


@pytest.mark.parametrize("name", ["PROG050_verify", "UPD020_verify"])
@pytest.mark.parametrize("fw_mismatch, bullet", [
    ("0.4.0", "firmware 0.4.0, the driver needs 0.4.1"),  # [Unhappy] "see BOND display"
    (None, "Failed init, see BOND display"),
])
def test_bond_verify_shows_the_firmware_mismatch(monkeypatch, name, fw_mismatch, bullet):
    """the BOND display shows no failure when only the firmware version is wrong"""
    path = "/devices/usb1/1-2/1-2:1.0/tty/ttyACM0"
    item = make_item(bond_example.bond_P00xx, delay=4)
    item._teensy_usb_path = path
    item.teensy.set_port = lambda port: None
    item.teensy.init = lambda skip_max11311: False
    item.teensy.fw_mismatch, item.teensy.my_version = fw_mismatch, "0.4.1"
    monkeypatch.setattr(bond_example, "teensy_ports", lambda: [("/dev/ttyACM0", path)])
    getattr(item, name)()
    assert item.ended == [ResultAPI.RECORD_RESULT_INTERNAL_ERROR]
    assert item.bullets[-1] == bullet


@pytest.mark.parametrize("script_file, module", [
    ("BOND_v0/bond_progfresh_0.scr", bond_example), ("BOND_v0/bond_update_0.scr", bond_example),
    ("teensy4_v0/teensy4_ProgFresh_0.scr", teensy4_example),
    ("teensy4_v0/teensy4_Update_0.scr", teensy4_example)])
def test_item_timeout_is_longer_than_the_loader(script_file, module):
    """[Unhappy] with the default item timeout, 10 s, the item timed out while the operator
    looked for the button, or while other channels were updated"""
    with open(EXAMPLES + script_file) as f:
        script = jstyleson.load(f)
    items = {i["id"]: i.get("timeout", ResultAPI.TESTITEM_TIMEOUT)
             for t in script["tests"] for i in t["items"]}
    if "PROG020_program" in items:
        assert items["PROG020_program"] > module.PROG_TIMEOUT_S
    else:
        assert items["UPD010_update"] > 4 * 2 * module.UPD_TIMEOUT_S  # 4 boards, 2 attempts
    assert list(items)[-1] == "PROG990_TEARDOWN"


@BOTH
@pytest.mark.parametrize("lsusb, result", [
    ("ID 16c0:0483 Van Ooijen Technische Informatica Teensyduino Serial", None),
    ("ID 16c0:0486 Van Ooijen Technische Informatica Teensyduino RawHID", None),
    # [Unhappy] a memory wiped Teensy, teensy4_v0 did not count it
    ("ID 16c0:0478 Van Ooijen Technische Informatica Teensy Halfkay Bootloader", None),
    ("ID 1d6b:0002 Linux Foundation 2.0 root hub", ResultAPI.RECORD_RESULT_INTERNAL_ERROR),
    # [Unhappy] another product with the shared vendor id, such as a USBasp, was counted
    ("ID 16c0:0483 Van Ooijen Technische Informatica Teensyduino Serial\n"
     "ID 16c0:05dc Van Ooijen Technische Informatica shared ID for use with libusb", None),
    ("ID 16c0:05dc Van Ooijen Technische Informatica shared ID for use with libusb",
     ResultAPI.RECORD_RESULT_INTERNAL_ERROR),
    ("ID 16c0:0483 Teensyduino Serial\nID 16c0:0478 Teensy Halfkay Bootloader",
     ResultAPI.RECORD_RESULT_INTERNAL_ERROR),
])
def test_prog_check_counts_teensys(loader, module, cls, lsusb, result):
    loader.outputs = [lsusb]
    item = make_item(cls)
    item.PROG010_check()
    assert item.ended == [result]


# ---- teensy4_Update_0.scr ----------------------------------------------------------------------

def test_teensy4_update_setup_takes_any_firmware_version():
    """[Unhappy] UPD000_SETUP called init(), which refuses the old firmware to be updated"""
    with open(EXAMPLES + "teensy4_v0/teensy4_Update_0.scr") as f:
        drivers = jstyleson.load(f)["config"]["drivers"]
    assert drivers == [hwdrv_teensy4_update.__name__]

    item = make_item(teensy4_example.teensy4_P00xx)
    teensy, item.teensy = item.teensy, None
    item.shared_state = SharedState()
    item.shared_state.add_drivers(hwdrv_teensy4_update.DRIVER_TYPE, [
        {"id": 0, "hwdrv": teensy, "unique_id": "uid", "fw_version": "0.1.0",
         "usb_path": "/devices/usb1/1-2/1-2:1.0/tty/ttyACM0"}], False)
    item.UPD000_SETUP()
    assert item.ended == [None]
    assert item.teensy is teensy
    assert item.record.measurements == {"teensy4_id": "uid", "teensy4_version_old": "0.1.0"}


def test_teensy4_update_setup_without_driver():
    """[Unhappy] a script with another driver, such as an old copy with hwdrv_teensy4"""
    item = make_item(teensy4_example.teensy4_P00xx)
    item.shared_state = SharedState()
    item.UPD000_SETUP()
    assert item.ended == [ResultAPI.RECORD_RESULT_INTERNAL_ERROR]


# ---- bullets and prompts -----------------------------------------------------------------------

@BOTH
def test_prog_setup_bullet_is_not_cut_off(module, cls):
    """[Unhappy] teensy4_v0 showed the driver dict, Prism cut it off before the channel"""
    item = make_item(cls)
    item.shared_state = SharedState()
    driver_type = getattr(module, "DRIVER_TYPE_PROG", module.DRIVER_TYPE)
    item.shared_state.add_drivers(driver_type, [
        {"id": 0, "version": "0.0", "unique_id": "0.0"}], False)
    item.PROG000_SETUP()
    assert item.ended == [None]
    assert item.bullets == [f"teensy4 {driver_type} ch 0"]
    assert len(item.bullets[0]) <= item.BULLET_TEXT_MAX_LENGTH


def test_config_shows_the_name_that_is_replaced():
    """[Unhappy] a bullet shows 60 characters, the name the BOND had was cut off"""
    item = make_item(bond_example.bond_P00xx, prompt_timeout=1)
    item._bond_name = "NEW-NAME-15-CHA"
    item.teensy.bond_config_get = lambda: {"success": True, "result": {
        "vbat_shunt_mohm": 200, "vdut_shunt_mohm": 200, "battemu_fitted": True,
        "name": "OLD-NAME-15-CHA"}}
    answers = [0, 0, 1, 1]  # 200, 200, Not fitted, Cancel
    item.input_button = lambda buttons, timeout: {"success": True, "button": answers.pop(0)}
    item.PROG040_config()
    assert item.ended == [ResultAPI.RECORD_RESULT_FAIL]  # cancelled
    assert "R50 200, R27 200 mOhm, battemu Not fitted" in item.bullets
    assert "name NEW-NAME-15-CHA (was OLD-NAME-15-CHA)" in item.bullets
    assert max(len(b) for b in item.bullets) <= item.BULLET_TEXT_MAX_LENGTH


@pytest.mark.parametrize("item_args, options, expected", [
    ({}, {}, ResultAPI.TESTITEM_TIMEOUT),
    ({}, {"timeout": 40}, 40),
    ({"timeout": 30}, {"timeout": 40}, 30),
])
def test_led_prompt_waits_as_long_as_the_item(item_args, options, expected):
    """[Unhappy] the prompt ended after 10 s, also with a longer item timeout"""
    item = make_item(teensy400xx)
    item.item_start = lambda: attrdict({"item": {"set": True, **item_args}, "options": options,
                                        "record": item.record})
    item.teensy.led = lambda state: {"success": True, "result": {}}
    timeouts = []

    def input_button(buttons, timeout=10):
        timeouts.append(timeout)
        return {"success": True, "button": 0, "err": None}

    item.input_button = input_button
    item.T010_led()
    assert item.ended == [ResultAPI.RECORD_RESULT_PASS]
    assert timeouts == [expected]


# ---- script headers ----------------------------------------------------------------------------

@pytest.mark.parametrize("path", sorted(glob.glob(EXAMPLES + "BOND_v0/*.scr") +
                                        glob.glob(EXAMPLES + "teensy4_v0/*.scr")))
def test_script_header_names_files_of_its_own_board(path):
    """[Unhappy] the headers named a README.txt that does not exist, and bond_progfresh_0.scr
    gave a command that loads the teensy4 firmware on a BOND"""
    with open(path) as f:
        comments = [line for line in f if line.lstrip().startswith("//")]
    for line in comments:
        for name in re.findall(r"public/prism/\S+\.(?:md|txt)", line):
            assert os.path.isfile(name), name
        command = re.search(r"~/git/scripts/(\S+)\$ (\S+teensy_loader_cli) .* (\S+\.hex)", line)
        if command:
            folder, cli, hex_file = command.groups()
            assert folder == os.path.dirname(path).replace(os.sep, "/")
            assert os.path.isfile(os.path.join(folder, cli))
            assert os.path.isfile(os.path.join(folder, hex_file))


@pytest.mark.parametrize("cli", ["A4401_BOND/A4401_BOND_cli.py", "teensy4/Teensy4_cli.py"])
def test_cli_help_shows_the_accepted_states(cli):
    """[Unhappy] the help example was write_gpio --state False, which the CLI refuses"""
    with open("public/prism/drivers/" + cli) as f:
        text = f.read()
    assert "{True,False}" not in text and "--state False" not in text
    assert "choices=('1', '0')" in text and "--state {1,0}" in text
