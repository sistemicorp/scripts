"""Tests for the programming and update items of the BOND_v0 and teensy4_v0 example scripts.

Run from the scripts repo root: python -m pytest tests
No hardware is used, teensy_loader_cli and lsusb are replaced with fakes.
"""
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
from public.prism.api import ResultAPI
from public.prism.drivers.teensy4 import hwdrv_teensy4_update
from public.prism.scripts.example.BOND_v0 import bond_P00xx as bond_example
from public.prism.scripts.example.teensy4_v0 import teensy4_P00xx as teensy4_example

EXAMPLES = "public/prism/scripts/example/"
HEX = "teensy4_server.ino.hex"
LOADER_OK = "Found HalfKay Bootloader\nProgramming....\nBooting\n"

BOND = (bond_example, bond_example.bond_P00xx)
TEENSY4 = (teensy4_example, teensy4_example.teensy4_P00xx)
BOTH = pytest.mark.parametrize("module, cls", [BOND, TEENSY4], ids=["BOND_v0", "teensy4_v0"])


class FakeTeensy:
    """The driver, no init(): it refuses a board that runs another firmware version"""

    def reboot_to_bootloader(self):
        return {"success": True, "result": {}}

    def close(self):
        pass


class FakeRecord:
    def __init__(self):
        self.measurements = {}

    def measurement(self, name, value, unit):
        self.measurements[name] = value
        return True, ResultAPI.RECORD_RESULT_PASS, f"{name} {value}"


def make_item(cls, **item_args):
    item = cls.__new__(cls)
    item.logger = logging.getLogger("test.loader")
    item.chan = 0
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
    fake = types.SimpleNamespace(outputs=[], timeouts=[])

    def run(cmd, stdout=None, stderr=None, text=False, timeout=None):
        fake.timeouts.append(timeout)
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
