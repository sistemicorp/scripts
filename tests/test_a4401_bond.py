"""Tests for public/prism/drivers/A4401_BOND (BOND driver, CLI and hwdrv).

Run from the scripts repo root: python -m pytest tests
No BOND hardware is used, the simpleRPC link is replaced with a fake.
"""
import io
import itertools
import json
import logging
import os
import re
import runpy
import struct
import sys
import time
import types

import pytest
import serial
from serial import SerialException, SerialTimeoutException
from simple_rpc import Interface, io as simple_rpc_io, simple_rpc as simple_rpc_module
from simple_rpc.protocol import parse_line

from core.const import NOTICE_TYPE
from core.test_item import TestItemStopped
from public.prism.api import ResultAPI
from public.prism.drivers.A4401_BOND import A4401_BOND as bond_module
from public.prism.drivers.A4401_BOND import hwdrv_A4401_BOND as hwdrv_module
from public.prism.drivers.A4401_BOND.A4401_BOND import A4401_BOND

DRIVER_DIR = os.path.dirname(bond_module.__file__)
HDR_DEF = os.path.join(DRIVER_DIR, "pogo_hdr_definition._json")
EXAMPLE_HDR_DEF = "public/prism/scripts/example/BOND_v0/assets/pogo_hdr_definition._json"
CLI = os.path.join(DRIVER_DIR, "A4401_BOND_cli.py")
FW_VERSION = A4401_BOND(None).my_version

MINIMAL_HDR = {
    "gpo_mv": 3300, "gpi_mv": 1000,
    "1": {"mode": "DAC,GPO", "port": "10,1"},
    "2": {"mode": "ADC", "port": "6"},
    "3": {"mode": "GPI", "port": "0"},
    "4": {"mode": None, "port": None},
}


class FakeRPC:
    """Stands in for simple_rpc Interface, answers every method with success."""

    def __init__(self, results=None, raises=None):
        self.calls = []
        self.results = results or {}
        self.raises = raises or {}
        self.device = {"methods": {"version": {}, "status": {}, "bist_voltage": {}}}

    def call_method(self, name, *args):
        self.calls.append((name, args))
        if name in self.raises:
            raise self.raises[name]
        result = self.results.get(name, {})
        if callable(result):
            result = result(*args)
        if name == "version":
            result = {"version": FW_VERSION}
        if name == "status":
            result = {"setup_fail_code": 0}
        if name == "bist_voltage":
            result = {"pass": True}
        if name == "bond_config_get" and name not in self.results:
            result = {"name": A4401_BOND.NAME_DEFAULT}
        success = not (isinstance(result, dict) and "error" in result)
        return json.dumps({"success": success, "method": name, "result": result})

    def names(self):
        return [c[0] for c in self.calls]

    def close(self):
        pass


def write_hdr(tmp_path, headers, calibrate=False):
    config = dict(headers)
    config["calibrate_battery_emulator"] = calibrate
    path = tmp_path / "hdr._json"
    path.write_text("// comment line\n" + json.dumps(config))
    return str(path)


def make_bond(header_def=HDR_DEF, rpc=None):
    bond = A4401_BOND("/dev/null", loggerIn=logging.getLogger("test.bond"),
                      header_def_filename=header_def)
    bond.rpc = rpc or FakeRPC()
    return bond


def test_shipped_header_files_are_identical():
    with open(HDR_DEF) as a, open(EXAMPLE_HDR_DEF) as b:
        assert a.read() == b.read()


def test_shipped_header_file_loads():
    bond = make_bond()
    assert bond._load_config(HDR_DEF)
    assert bond._hdr_pins[1][1] == {"GPO": 1}
    assert bond._hdr_pins[1][9] == {"ADC": 6}
    assert bond._hdr_pins[3][16] == {}


def test_vbus_port_is_always_configured(tmp_path):
    hdr = {"gpo_mv": 3300, "gpi_mv": 1000, "2": {"mode": "GPO", "port": "8"}}
    bond = make_bond(write_hdr(tmp_path, {"3": hdr}))
    assert bond.init()
    hdr_init = [c for c in bond.rpc.calls if c[0] == "bond_max_hdr_init"]
    assert hdr_init == [("bond_max_hdr_init",
                         (3, [11], 1, [], 0, [8, 9], 2, [], 0, 3300, 1000))]


def test_init_sends_header_ports(tmp_path):
    bond = make_bond(write_hdr(tmp_path, {"1": MINIMAL_HDR}))
    assert bond.init()
    hdr_init = [c for c in bond.rpc.calls if c[0] == "bond_max_hdr_init"]
    assert hdr_init == [("bond_max_hdr_init",
                         (1, [6, 11], 2, [10], 1, [1], 1, [0], 1, 3300, 1000))]
    assert bond.rpc.names()[-1] == "reset"


def test_init_without_battery_calibration(tmp_path):
    """[Edge] calibrate_battery_emulator false used to fail init (iox_vbat_con gate)"""
    bond = make_bond(write_hdr(tmp_path, {"1": MINIMAL_HDR}, calibrate=False))
    assert bond.init()
    assert "bond_batt_emu_cal" not in bond.rpc.names()


def test_init_with_battery_calibration(tmp_path):
    bond = make_bond(write_hdr(tmp_path, {"1": MINIMAL_HDR}, calibrate=True))
    assert bond.init()
    assert "bond_batt_emu_cal" in bond.rpc.names()


def test_init_configure_headers_false(tmp_path):
    bond = make_bond(write_hdr(tmp_path, {"1": MINIMAL_HDR}))
    assert bond.init(configure_headers=False)
    assert "bond_max_hdr_init" not in bond.rpc.names()
    assert bond.bond_max_hdr_adc(1, 2)["success"]


def test_init_version_mismatch():
    """[Unhappy]"""
    rpc = FakeRPC()
    rpc.call_method = lambda name, *a: json.dumps(
        {"success": True, "method": name, "result": {"version": "0.0.0"}})
    bond = make_bond(rpc=rpc)
    assert not bond.init()


@pytest.mark.parametrize("pins, reason", [
    ({"1": {"mode": "ADC", "port": "6"}, "2": {"mode": "DAC", "port": "6"}}, "port used twice"),
    ({"1": {"mode": "FOO", "port": "6"}}, "invalid mode"),
    ({"1": {"mode": "DAC,GPO", "port": "6"}}, "mode/port length mismatch"),
    ({"1": {"mode": "ADC", "port": "11"}}, "port 11 is reserved"),
    ({"1": {"mode": "ADC", "port": "x"}}, "port not a number"),
])
def test_load_config_rejects(tmp_path, pins, reason):
    """[Unhappy] these were logged and skipped, or overflowed the firmware init table"""
    hdr = {"gpo_mv": 3300, "gpi_mv": 1000}
    hdr.update(pins)
    bond = make_bond()
    assert not bond._load_config(write_hdr(tmp_path, {"1": hdr})), reason


def test_load_config_rejects_vbus_port(tmp_path):
    """[Unhappy] HDR3 port 9 is the VBUS relay, the driver owns it"""
    hdr = {"gpo_mv": 3300, "gpi_mv": 1000, "16": {"mode": "GPO", "port": "9"}}
    bond = make_bond()
    assert not bond._load_config(write_hdr(tmp_path, {"3": hdr}))


def test_ldo_set_range():
    """[Unhappy]"""
    bond = make_bond()
    assert not bond.bond_ldo_set(599)["success"]
    assert not bond.bond_ldo_set(3901)["success"]
    assert bond.bond_ldo_set(3300)["success"]
    assert bond.rpc.calls == [("bond_ldo_set", (3300,))]


@pytest.mark.parametrize("levels", [
    {"gpi_mv": 1000},                       # gpo_mv missing, used to raise KeyError
    {"gpo_mv": 10001, "gpi_mv": 1000},
    {"gpo_mv": 3300, "gpi_mv": 2501},
])
def test_load_config_rejects_levels(tmp_path, levels):
    """[Unhappy]"""
    bond = make_bond()
    assert not bond._load_config(write_hdr(tmp_path, {"1": levels}))


def test_dac_on_dual_mode_pin(tmp_path):
    """[Edge] a "DAC,GPO" pin was rejected for both modes"""
    bond = make_bond(write_hdr(tmp_path, {"1": MINIMAL_HDR}))
    assert bond._load_config(bond._header_def_filename)
    assert bond.bond_max_hdr_dac(1, 1, 3300)["success"]
    assert bond.rpc.calls[-1] == ("bond_max_hdr_dac", (1, 10, 3300))
    assert bond.bond_max_hdr_gpo(1, 1, True)["success"]
    assert bond.rpc.calls[-1] == ("bond_max_hdr_gpo", (1, 1, True))


def test_header_pin_mode_errors(tmp_path):
    """[Unhappy] errors name the called method"""
    bond = make_bond(write_hdr(tmp_path, {"1": MINIMAL_HDR}))
    assert bond._load_config(bond._header_def_filename)
    r = bond.bond_max_hdr_dac(1, 2, 1000)
    assert not r["success"] and r["method"] == "bond_max_hdr_dac"
    assert not bond.bond_max_hdr_gpi(1, 2)["success"]
    assert not bond.bond_max_hdr_adc(1, 99)["success"]
    assert not bond.bond_max_hdr_adc(5, 1)["success"]
    assert not bond.bond_max_hdr_dac(1, 1, 10001)["success"]
    assert bond.bond_max_hdr_gpi(1, 3)["success"]
    assert bond.rpc.names() == ["bond_max_hdr_gpi"]


def test_header_api_before_config():
    """[Unhappy]"""
    bond = make_bond()
    assert not bond.bond_max_hdr_adc(1, 2)["success"]


def test_serial_error_is_a_failed_response():
    """[Unhappy] a USB unplug raised SerialException into the test script"""
    bond = make_bond(rpc=FakeRPC(raises={"vbat_read": SerialException("unplugged")}))
    r = bond.vbat_read()
    assert r["success"] is False
    assert "unplugged" in r["result"]["error"]


def test_call_when_closed():
    """[Unhappy]"""
    bond = make_bond()
    bond.close()
    assert not bond.reset()["success"]


@pytest.mark.parametrize("state, closed", [(1, True), (0, False)])
def test_jig_closed_detect(state, closed):
    bond = make_bond(rpc=FakeRPC(results={"read_gpio": {"state": state}}))
    assert bond.jig_closed_detect() is closed


def test_jig_closed_detect_error():
    """[Unhappy]"""
    bond = make_bond(rpc=FakeRPC(results={"read_gpio": {"error": "x"}}))
    assert bond.jig_closed_detect() is None


def test_jig_close_check_invalid_gpio(monkeypatch):
    """[Unhappy] the range check was MIN < x > MAX"""
    bond = make_bond()
    monkeypatch.setattr(bond, "JIG_CLOSE_GPIO", 42)
    assert not bond._jig_close_check()
    monkeypatch.setattr(bond, "JIG_CLOSE_GPIO", -1)
    assert not bond._jig_close_check()
    monkeypatch.setattr(bond, "JIG_CLOSE_GPIO", 6)
    assert bond._jig_close_check()


def test_list_methods():
    """[Edge] list() used a missing attribute"""
    assert make_bond().list() == ["version", "status", "bist_voltage"]


class FakeCliBond:
    """Stands in for A4401_BOND in the CLI, every header ADC read fails."""
    closed = False

    def __init__(self, *args, **kwargs):
        pass

    def init(self, configure_headers=True):
        FakeCliBond.configure_headers = configure_headers
        return True

    def bond_max_hdr_adc(self, hdr, pin):
        return {"success": False, "result": {"error": "bad pin"}}

    def version(self):
        return {"success": True}

    def temperature(self):
        return {"success": True}

    def close(self):
        FakeCliBond.closed = True


@pytest.mark.parametrize("argv, code", [
    (["-p", "x", "bond_max_hdr_adc", "--header", "1", "--pin", "6"], 1),
    (["-p", "x", "-n", "temperature"], 0),
])
def test_cli_exit_code(monkeypatch, argv, code):
    """[Unhappy] the CLI always exited 0"""
    fake = types.ModuleType("A4401_BOND")
    fake.A4401_BOND = FakeCliBond
    monkeypatch.setitem(sys.modules, "A4401_BOND", fake)
    monkeypatch.setattr(sys, "argv", ["A4401_BOND_cli.py"] + argv)
    with pytest.raises(SystemExit) as e:
        runpy.run_path(CLI, run_name="__main__")
    assert e.value.code == code
    assert FakeCliBond.closed
    assert FakeCliBond.configure_headers == ("-n" not in argv)


class FakeUdevDevice:
    def __init__(self, node, path):
        self.device_node = node
        self.device_path = path

    def find_parent(self, subsystem, device_type):
        return types.SimpleNamespace(attributes={"manufacturer": b"Teensyduino"})


class FakeHwdrvBond:
    """Stands in for A4401_BOND in the hwdrv, init fails on /dev/ttyACM9, the BOND on
    /dev/ttyACM7 is named OTHER."""
    JIG_CLOSE_GPIO = 6
    closed = []

    def __init__(self, port, loggerIn=None, header_def_filename=None, name=None):
        self.port = port
        self.header_def_filename = header_def_filename
        self.name = name
        self.name_mismatch = None
        self.config = {"name": "OTHER" if port == "/dev/ttyACM7" else name}

    def config_summary(self):
        return f"name {self.config['name']}"

    def init(self):
        if self.port == "/dev/ttyACM7" and self.name != "OTHER":
            self.name_mismatch = "OTHER"
            return False
        return self.port != "/dev/ttyACM9"

    def unique_id(self):
        return {"success": True, "result": {"unique_id": "uid-" + self.port}}

    def close(self):
        FakeHwdrvBond.closed.append(self.port)

    def jig_closed_detect(self):
        return False

    def show_pass_fail(self, p=False, f=False, o=False):
        pass

    def jig_reset(self):
        pass


@pytest.fixture
def fake_udev(monkeypatch):
    devices = Devices()
    context = types.SimpleNamespace(list_devices=lambda subsystem: devices)
    monkeypatch.setattr(hwdrv_module.pyudev, "Context", lambda: context)
    monkeypatch.setattr(hwdrv_module, "A4401_BOND", FakeHwdrvBond)
    monkeypatch.setattr(hwdrv_module, "pub_notice", devices.pub_notice)
    FakeHwdrvBond.closed = []
    return devices


class Devices(list):
    """udev device list, notices holds the pub_notice messages, notice_types their types"""

    def __init__(self):
        super().__init__()
        self.notices, self.notice_types = [], []

    def pub_notice(self, msg, sender=None, type=NOTICE_TYPE.NORMAL):
        self.notices.append(msg)
        self.notice_types.append(type)


BOND_ARGS = {"hdr_def": "hdr._json", "name": "EXAMPLE"}
EXAMPLE_TARGET = {"target": "EXAMPLE"}


def test_hwdrv_discovers_and_orders_by_usb_path(fake_udev):
    fake_udev += [FakeUdevDevice("/dev/ttyACM2", "/usb3/3-2.4"),
                  FakeUdevDevice("/dev/ttyACM1", "/usb3/3-2.1"),
                  FakeUdevDevice("/dev/ttyS0", "/serial")]
    num, driver_type, drivers = hwdrv_module.HWDriver().discover_channels(BOND_ARGS)
    assert num == 2 and driver_type == "A4401_BOND"
    assert [(d["id"], d["port"]) for d in drivers] == [(0, "/dev/ttyACM1"), (1, "/dev/ttyACM2")]
    assert drivers[0]["unique_id"] == "uid-/dev/ttyACM1"


def test_hwdrv_skips_non_teensy_ports(fake_udev):
    """[Unhappy] a non-Teensy port hangs the simpleRPC handshake, it must not be opened"""
    stlink = FakeUdevDevice("/dev/ttyACM0", "/usb3/3-2.3")
    stlink.find_parent = lambda *a: types.SimpleNamespace(
        attributes={"manufacturer": b"STMicroelectronics"})
    fake_udev.append(stlink)
    num, _, _ = hwdrv_module.HWDriver().discover_channels(BOND_ARGS)
    assert num == -1 and FakeHwdrvBond.closed == []


def test_hwdrv_init_failure_closes_port(fake_udev):
    """[Unhappy] a failed init left the serial port open, and none found returned 0"""
    fake_udev.append(FakeUdevDevice("/dev/ttyACM9", "/usb3/3-2.9"))
    num, _, drivers = hwdrv_module.HWDriver().discover_channels(BOND_ARGS)
    assert num == -1 and drivers == []
    assert FakeHwdrvBond.closed == ["/dev/ttyACM9"]


def test_hwdrv_unique_id_failure_closes_port(fake_udev, monkeypatch):
    """[Unhappy]"""
    monkeypatch.setattr(FakeHwdrvBond, "unique_id",
                        lambda self: {"success": False, "result": {"error": "x"}})
    fake_udev.append(FakeUdevDevice("/dev/ttyACM1", "/usb3/3-2.1"))
    num, _, drivers = hwdrv_module.HWDriver().discover_channels(BOND_ARGS)
    assert num == -1 and drivers == []
    assert FakeHwdrvBond.closed == ["/dev/ttyACM1"]


def test_hwdrv_only_uses_bonds_with_the_name(fake_udev):
    """[Happy] a BOND with another name (another station or jig) is skipped and closed"""
    fake_udev += [FakeUdevDevice("/dev/ttyACM7", "/usb3/3-2.1"),
                  FakeUdevDevice("/dev/ttyACM2", "/usb3/3-2.4")]
    num, _, drivers = hwdrv_module.HWDriver().discover_channels(BOND_ARGS)
    assert num == 1 and [(d["id"], d["port"], d["name"]) for d in drivers] == \
        [(0, "/dev/ttyACM2", "EXAMPLE")]
    assert FakeHwdrvBond.closed == ["/dev/ttyACM7"]
    assert "Found 1 BOND named EXAMPLE" in fake_udev.notices[-1]


def test_hwdrv_no_bond_with_the_name_lists_the_names_found(fake_udev):
    """[Unhappy] the operator sees which names were found, not just 'no BOND found'"""
    fake_udev.append(FakeUdevDevice("/dev/ttyACM7", "/usb3/3-2.1"))
    num, _, drivers = hwdrv_module.HWDriver().discover_channels(BOND_ARGS)
    assert num == -1 and drivers == []
    assert "no BOND named EXAMPLE found, found BONDs named OTHER" in fake_udev.notices[-1]


@pytest.mark.parametrize("args", [
    "hdr._json", None, {"hdr_def": "hdr._json"}, {"name": "EXAMPLE"},
    {"hdr_def": "hdr._json", "name": "A" * 16}, {"hdr_def": "hdr._json", "name": ""},
    {"hdr_def": "hdr._json", "name": "BAD NAME"}, {"hdr_def": "hdr._json", "name": 5},
    {"hdr_def": "hdr._json", "name": "EXAMPLE", "nmae": "X"},
])
def test_hwdrv_rejects_bad_arguments(fake_udev, args):
    """[Unhappy] the old string argument, a missing or invalid name, are refused, no BOND is
    opened"""
    fake_udev.append(FakeUdevDevice("/dev/ttyACM2", "/usb3/3-2.4"))
    num, _, drivers = hwdrv_module.HWDriver().discover_channels(args)
    assert num == -1 and drivers == []
    assert FakeHwdrvBond.closed == [] and "driver argument" in fake_udev.notices[-1]
    assert fake_udev.notice_types == [NOTICE_TYPE.ERROR]


def test_hwdrv_bond_all_is_a_valid_argument(fake_udev):
    fake_udev.append(FakeUdevDevice("/dev/ttyACM2", "/usb3/3-2.4"))
    num, _, _ = hwdrv_module.HWDriver().discover_channels({"hdr_def": "h", "name": "BOND_ALL"})
    assert num == 1 and "Found 1 BOND (any name)!" in fake_udev.notices[-1]


def test_hwdrv_passes_name_and_header_file(fake_udev, monkeypatch):
    made = []
    monkeypatch.setattr(hwdrv_module, "A4401_BOND",
                        lambda *a, **k: made.append(FakeHwdrvBond(*a, **k)) or made[-1])
    fake_udev.append(FakeUdevDevice("/dev/ttyACM2", "/usb3/3-2.4"))
    hwdrv_module.HWDriver().discover_channels({"hdr_def": "x._json", "name": "LINE-2.A_b"})
    assert (made[0].header_def_filename, made[0].name) == ("x._json", "LINE-2.A_b")


def test_init_refuses_bond_with_another_name():
    """[Happy] a BOND of another station is not configured: no header ports sent, no reset"""
    rpc = FakeRPC(results={"bond_config_get": {"name": "OTHER"}})
    bond = make_bond(rpc=rpc)
    bond._name = "EXAMPLE"
    assert not bond.init()
    assert bond.name_mismatch == "OTHER"
    assert rpc.names() == ["version", "bond_config_get"]


def test_init_accepts_bond_with_the_name():
    bond = make_bond()
    bond._name = A4401_BOND.NAME_DEFAULT
    assert bond.init() and bond.name_mismatch is None
    assert "bond_config_get" in bond.rpc.names()


def test_init_bond_all_takes_any_name():
    """[Happy] BOND_ALL self tests every attached BOND, whatever its name"""
    rpc = FakeRPC(results={"bond_config_get": {"name": "OTHER"}})
    bond = make_bond(rpc=rpc)
    bond._name = A4401_BOND.NAME_ALL
    assert bond.init() and bond.config["name"] == "OTHER"


def test_bond_all_is_never_written():
    """[Unhappy] a BOND named BOND_ALL would match every script"""
    bond = make_bond()
    assert not bond.bond_config_set(200, 200, True, "BOND_ALL")["success"]
    assert "bond_config_set" not in bond.rpc.names()
    with open(os.path.join(DRIVER_DIR, "server", "teensy4_server", "bond_config.h")) as f:
        assert f'#define BOND_CONFIG_NAME_ALL            "{A4401_BOND.NAME_ALL}"' in f.read()


def test_init_without_name_takes_any_bond_and_reads_config():
    """[Edge] the update/prog scripts reconnect with init() and no name, any BOND is fine"""
    rpc = FakeRPC(results={"bond_config_get": {"name": "OTHER", "vbat_shunt_mohm": 50}})
    bond = make_bond(rpc=rpc)
    assert bond.init()
    assert bond.config == {"name": "OTHER", "vbat_shunt_mohm": 50}
    assert "name OTHER" in bond.config_summary() and "R27 50 mOhm" in bond.config_summary()


def test_init_fails_without_config():
    """[Unhappy] a firmware of this version always has bond_config_get"""
    rpc = FakeRPC(results={"bond_config_get": {"error": "EEPROM"}})
    assert not make_bond(rpc=rpc).init()


def test_hwdrv_channel_has_the_config(fake_udev):
    """[Happy] the found BOND's board config is in its channel and logged"""
    fake_udev.append(FakeUdevDevice("/dev/ttyACM2", "/usb3/3-2.4"))
    _, _, drivers = hwdrv_module.HWDriver().discover_channels(BOND_ARGS)
    assert drivers[0]["config"] == {"name": "EXAMPLE"}


# ---- firmware update (bond_update_0.scr) -------------------------------------------------------

from public.prism.drivers.A4401_BOND import hwdrv_A4401_BOND_update as update_module  # noqa: E402


from public.prism.drivers.A4401_BOND import hwdrv_A4401_BOND_prog as prog_module  # noqa: E402


@pytest.mark.parametrize("args, ok", [
    ({"name": "EXAMPLE"}, True), (None, False), ({}, False), ({"name": "A" * 16}, False),
    ({"name": "EXAMPLE", "x": 1}, False), ("EXAMPLE", False), ({"name": "BOND_ALL"}, False),
])
def test_prog_hwdrv_needs_name(monkeypatch, args, ok):
    """[Happy] bond_progfresh_0.scr names the BOND it brings up"""
    monkeypatch.setattr(prog_module, "pub_notice", lambda *a, **k: None)
    num, _, drivers = prog_module.HWDriver().discover_channels(args)
    if ok:
        assert num == 1 and drivers[0]["name"] == "EXAMPLE"
    else:
        assert num == -1 and drivers == []


class FakeUpdateBond:
    """Stands in for A4401_BOND in the update hwdrv, runs old firmware 0.1.0,
    connect fails on /dev/ttyACM9, a plain Teensy4 (teensy4_server) is on /dev/ttyACM4."""
    closed = []

    def __init__(self, port, loggerIn=None, header_def_filename=None):
        self.port = port
        self.rpc = object()

    def list(self):
        methods = ["version", "unique_id", "reboot_to_bootloader"]
        return methods if self.port == "/dev/ttyACM4" else methods + ["bist_voltage"]

    def connect(self):
        return self.port != "/dev/ttyACM9"

    def init(self, *a, **k):
        raise AssertionError("the update hwdrv must not call init(), it checks the version")

    def version(self):
        return {"success": True, "result": {"version": "0.1.0"}}

    def bond_config_get(self):
        # ttyACM5 runs 0.4.0 named LINE2, ttyACM6 a firmware without bond_config_get, the
        # others a firmware before 0.4.0 (config without a name)
        if self.port == "/dev/ttyACM5":
            return {"success": True, "result": {"name": "LINE2"}}
        if self.port in ("/dev/ttyACM4", "/dev/ttyACM6"):
            return {"success": False, "result": {"error": "Invalid method name"}}
        return {"success": True, "result": {"vbat_shunt_mohm": 200}}

    def unique_id(self):
        return {"success": True, "result": {"unique_id": "uid-" + self.port}}

    def close(self):
        FakeUpdateBond.closed.append(self.port)


@pytest.fixture
def fake_update_udev(monkeypatch):
    devices = Devices()
    context = types.SimpleNamespace(list_devices=lambda subsystem: devices)
    monkeypatch.setattr(hwdrv_module.pyudev, "Context", lambda: context)
    monkeypatch.setattr(update_module, "A4401_BOND", FakeUpdateBond)
    monkeypatch.setattr(update_module, "pub_notice", devices.pub_notice)
    FakeUpdateBond.closed = []
    return devices


def test_update_hwdrv_accepts_other_firmware_version(fake_update_udev):
    """[Unhappy] bond_update_0.scr used hwdrv_A4401_BOND, which refuses a BOND running another
    firmware version, so an old BOND could never be updated"""
    fake_update_udev += [FakeUdevDevice("/dev/ttyACM2", "/usb3/3-2.4"),
                         FakeUdevDevice("/dev/ttyACM1", "/usb3/3-2.1")]
    num, driver_type, drivers = update_module.HWDriver().discover_channels(EXAMPLE_TARGET)
    assert num == 2 and driver_type == "A4401_BOND_UPDATE"
    assert drivers[0]["name"] is None and drivers[0]["bond_name"] == "EXAMPLE"
    assert [(d["id"], d["port"]) for d in drivers] == [(0, "/dev/ttyACM1"), (1, "/dev/ttyACM2")]
    assert drivers[0]["fw_version"] == "0.1.0"
    assert drivers[0]["unique_id"] == "uid-/dev/ttyACM1"
    assert "play" not in drivers[0]  # the jig does not need to be closed
    assert FakeUpdateBond.closed == []


def test_update_hwdrv_connect_failure_closes_port(fake_update_udev):
    """[Unhappy]"""
    fake_update_udev.append(FakeUdevDevice("/dev/ttyACM9", "/usb3/3-2.9"))
    num, _, drivers = update_module.HWDriver().discover_channels(EXAMPLE_TARGET)
    assert num == -1 and drivers == []
    assert FakeUpdateBond.closed == ["/dev/ttyACM9"]
    assert fake_update_udev.notice_types == [NOTICE_TYPE.ERROR]


@pytest.mark.parametrize("method", ["version", "unique_id"])
def test_update_hwdrv_rpc_failure_closes_port(fake_update_udev, monkeypatch, method):
    """[Unhappy]"""
    monkeypatch.setattr(FakeUpdateBond, method,
                        lambda self: {"success": False, "result": {"error": "x"}})
    fake_update_udev.append(FakeUdevDevice("/dev/ttyACM1", "/usb3/3-2.1"))
    num, _, drivers = update_module.HWDriver().discover_channels(EXAMPLE_TARGET)
    assert num == -1 and drivers == []
    assert FakeUpdateBond.closed == ["/dev/ttyACM1"]


@pytest.mark.parametrize("args, ok", [
    ({"name": "NEW"}, True), ({"name": "A" * 16}, False), ({"nmae": "NEW"}, False),
    ("NEW", False), (None, False), ({"target": "%%BondName"}, False),
    ({"target": "EXAMPLE", "name": "NEW"}, False), ({"name": "BOND_ALL"}, False),
])
def test_update_hwdrv_name_argument(fake_update_udev, args, ok):
    """[Happy] bond_config_0.scr gives the name to write, any BOND is found whatever its name"""
    fake_update_udev.append(FakeUdevDevice("/dev/ttyACM1", "/usb3/3-2.1"))
    num, _, drivers = update_module.HWDriver().discover_channels(args)
    if ok:
        assert num == 1 and drivers[0]["name"] == "NEW"
    else:
        assert num == -1 and drivers == [] and FakeUpdateBond.closed == []
        assert fake_update_udev.notice_types == [NOTICE_TYPE.ERROR]


def test_update_hwdrv_target_picks_bonds_by_name(fake_update_udev):
    """[Happy] bond_update_0.scr updates only the BONDs named BondName, a firmware before
    0.4.0 (no name, or no bond_config_get) counts as EXAMPLE"""
    fake_update_udev += [FakeUdevDevice("/dev/ttyACM1", "/usb3/3-2.1"),
                         FakeUdevDevice("/dev/ttyACM5", "/usb3/3-2.5"),
                         FakeUdevDevice("/dev/ttyACM6", "/usb3/3-2.6")]
    num, _, drivers = update_module.HWDriver().discover_channels({"target": "EXAMPLE"})
    assert num == 2 and [d["port"] for d in drivers] == ["/dev/ttyACM1", "/dev/ttyACM6"]
    assert FakeUpdateBond.closed == ["/dev/ttyACM5"]

    FakeUpdateBond.closed = []
    num, _, drivers = update_module.HWDriver().discover_channels({"target": "LINE2"})
    assert num == 1 and drivers[0]["bond_name"] == "LINE2"
    assert drivers[0]["config"] == {"name": "LINE2"}

    num, _, drivers = update_module.HWDriver().discover_channels({"target": "BOND_ALL"})
    assert num == 3

    num, _, drivers = update_module.HWDriver().discover_channels({"target": "NOPE"})
    assert num == -1
    assert "no BOND named NOPE found, found BONDs named EXAMPLE, LINE2" in \
        fake_update_udev.notices[-1]


def test_update_script_target_is_a_substitution():
    """[Happy] the operator types the BOND name to update, it has no default"""
    import jstyleson
    with open("public/prism/scripts/example/BOND_v0/bond_update_0.scr") as f:
        script = jstyleson.load(f)
    assert script["config"]["drivers"][0][1] == {"target": "%%BondName"}
    sub = script["subs"]["BondName"]
    assert sub["widget"] == "textinput" and "default" not in sub
    assert re.fullmatch(sub["regex"], "A" * 15) and not re.fullmatch(sub["regex"], "A" * 16)
    assert not re.fullmatch(sub["regex"], "") and not re.fullmatch(sub["regex"], "MY BOND")


def test_connect_does_not_check_version():
    rpc = FakeRPC()
    bond = make_bond(rpc=rpc)
    assert bond.connect()
    assert rpc.calls == []
    assert bond.version()["success"]


def test_update_finds_port_on_same_usb_device(monkeypatch):
    """[Unhappy] the old matcher compared paths char by char, and raised IndexError when a
    tty device path was shorter than the cached one"""
    from public.prism.scripts.example.BOND_v0 import bond_P00xx as upd_module
    before = "/devices/pci0/usb3/3-2/3-2:1.0/tty/ttyACM0"
    after = [("/dev/ttyACM3", "/devices/pci0/usb3/3-1/3-1:1.0/tty/ttyACM3"),
             ("/dev/ttyACM1", "/devices/pci0/usb3/3-2/3-2:1.0/tty/ttyACM1"),
             ("/dev/ttyACM4", "/devices/x")]
    monkeypatch.setattr(upd_module, "teensy_ports", lambda: after)
    item = upd_module.bond_P00xx.__new__(upd_module.bond_P00xx)
    item.logger = logging.getLogger("test.upd")
    assert item._find_matching_ttyACM_from_usb_path(before) == "/dev/ttyACM1"
    monkeypatch.setattr(upd_module, "teensy_ports", lambda: after[:1])
    assert item._find_matching_ttyACM_from_usb_path(before) is None


# ---- board config (population options) ------------------------------------------------------

@pytest.mark.parametrize("args", [
    (0, 50, True, "EXAMPLE"), (50, 1001, True, "EXAMPLE"), (50, 50, 1, "EXAMPLE"),
    ("50", 50, True, "EXAMPLE"), (True, 50, True, "EXAMPLE"),
    (50, 50, True, "A" * 16), (50, 50, True, ""), (50, 50, True, "MY BOND"),
    (50, 50, True, "BOND\u00e9"), (50, 50, True, None), (50, 50, True, b"EXAMPLE"),
])
def test_bond_config_set_rejects(args):
    """[Unhappy] an invalid board config is refused before it reaches BOND"""
    bond = make_bond()
    response = bond.bond_config_set(*args)
    assert not response["success"]
    assert "bond_config_set" not in bond.rpc.names()


def test_bond_config_set_sends_values():
    """[Happy] a valid board config is sent in the firmware argument order"""
    bond = make_bond()
    assert bond.bond_config_set(200, 50, False, "A" * 15)["success"]
    assert ("bond_config_set", (200, 50, False, b"A" * 15)) in bond.rpc.calls


def test_name_firmware_matches_driver():
    """[Edge] the firmware and the driver agree on the name length, default and RPC"""
    server = os.path.join(DRIVER_DIR, "server", "teensy4_server")
    with open(os.path.join(server, "bond_config.h")) as f:
        header = f.read()
    assert re.search(rf"#define BOND_CONFIG_NAME_MAX\s+{A4401_BOND.NAME_MAX}\b", header)
    assert f'#define BOND_CONFIG_DEFAULT_NAME        "{A4401_BOND.NAME_DEFAULT}"' in header
    assert "String bond_config_set(int vbat_shunt_mohm, int vdut_shunt_mohm, " \
           "bool battemu_fitted, String name);" in header


@pytest.mark.parametrize("script, args", [
    ("bond_selftest_0.scr", {"hdr_def": EXAMPLE_HDR_DEF, "name": "EXAMPLE"}),
    ("bond_progfresh_0.scr", {"name": "EXAMPLE"}),
    ("bond_config_0.scr", {"name": "EXAMPLE"}),
])
def test_example_scripts_name_the_bond(script, args):
    """[Happy] the example scripts give the BOND name EXAMPLE as a driver argument"""
    import jstyleson
    path = os.path.join("public/prism/scripts/example/BOND_v0", script)
    with open(path) as f:
        drivers = jstyleson.load(f)["config"]["drivers"]
    assert drivers[0][1] == args


@pytest.mark.parametrize("jig_check", [-1, 3, True, "1", 1.0, None])
def test_bond_config_jig_set_rejects(jig_check):
    """[Unhappy] an invalid power up jig check is refused before it reaches BOND"""
    bond = make_bond()
    response = bond.bond_config_jig_set(jig_check)
    assert not response["success"]
    assert response["method"] == "bond_config_jig_set"
    assert "bond_config_jig_set" not in bond.rpc.names()


@pytest.mark.parametrize("jig_check", [A4401_BOND.JIG_CHECK_OFF, A4401_BOND.JIG_CHECK_CLOSED_HIGH,
                                       A4401_BOND.JIG_CHECK_CLOSED_LOW])
def test_bond_config_jig_set_sends_value(jig_check):
    """[Happy] 0 off, 1 BUTTON1 HIGH closed, 2 BUTTON1 LOW closed, as the firmware numbers them"""
    bond = make_bond()
    assert bond.bond_config_jig_set(jig_check)["success"]
    assert bond.rpc.calls[-1] == ("bond_config_jig_set", (jig_check,))


def test_jig_check_firmware_rpc_matches_driver():
    """[Edge] the driver calls an RPC the firmware exports, with the same values"""
    server = os.path.join(DRIVER_DIR, "server", "teensy4_server")
    with open(os.path.join(server, "teensy4_server.ino")) as f:
        assert "bond_config_jig_set, \"bond_config_jig_set:" in f.read()
    with open(os.path.join(server, "bond_config.h")) as f:
        header = f.read()
    assert "String bond_config_jig_set(int jig_check);" in header
    for name, value in (("OFF", A4401_BOND.JIG_CHECK_OFF),
                        ("CLOSED_HIGH", A4401_BOND.JIG_CHECK_CLOSED_HIGH),
                        ("CLOSED_LOW", A4401_BOND.JIG_CHECK_CLOSED_LOW)):
        assert re.search(rf"#define BOND_CONFIG_JIG_{name}\s+{value}\b", header)


class FakeCliConfigBond(FakeCliBond):
    """Stands in for A4401_BOND in the CLI, records the config calls."""
    calls = []

    def init(self, configure_headers=True):
        FakeCliConfigBond.calls.append("init")
        return True

    def connect(self):
        FakeCliConfigBond.calls.append("connect")
        return True

    def bond_config_set(self, vbat, vdut, battemu, name):
        FakeCliConfigBond.calls.append(("bond_config_set", vbat, vdut, battemu, name))
        return {"success": True}

    def bond_config_jig_set(self, jig_check):
        FakeCliConfigBond.calls.append(("bond_config_jig_set", jig_check))
        return {"success": True}

    def reboot(self):
        FakeCliConfigBond.calls.append("reboot")
        return {"success": True}

    def status(self):
        FakeCliConfigBond.calls.append("status")
        return {"success": True}

    def pd_status(self):
        FakeCliConfigBond.calls.append("pd_status")
        return {"success": True}

    def vdut_get_fault(self):
        FakeCliConfigBond.calls.append("vdut_get_fault")
        return {"success": True}


@pytest.mark.parametrize("argv, expected", [
    (["bond_config_set", "--vbat-shunt-mohm", "200", "--vdut-shunt-mohm", "50",
      "--battemu-fitted", "0", "--name", "LINE2"],
     ["connect", ("bond_config_set", 200, 50, False, "LINE2"), "reboot"]),
    (["bond_config_jig_set", "--jig-check", "2"],
     ["connect", ("bond_config_jig_set", 2), "reboot"]),
    (["status"], ["connect", "status"]),
    (["pd_status"], ["connect", "pd_status"]),
    (["-n", "vdut_get_fault"], ["connect", "vdut_get_fault"]),  # init() clears the latched fault
])
def test_cli_config_commands_skip_init(monkeypatch, argv, expected):
    """[Unhappy] the CLI could not reach a BOND that failed its self test, as init() refuses it"""
    FakeCliConfigBond.calls = []
    fake = types.ModuleType("A4401_BOND")
    fake.A4401_BOND = FakeCliConfigBond
    monkeypatch.setitem(sys.modules, "A4401_BOND", fake)
    monkeypatch.setattr(sys, "argv", ["A4401_BOND_cli.py", "-p", "x"] + argv)
    with pytest.raises(SystemExit) as e:
        runpy.run_path(CLI, run_name="__main__")
    assert e.value.code == 0
    assert FakeCliConfigBond.calls == expected


class FakeRecord:
    """Records measurements, a boolean False is a FAIL as in Prism"""

    def __init__(self):
        self.measurements = []

    def measurement(self, name, value, unit):
        self.measurements.append((name, value, unit))
        result = "FAIL" if unit == ResultAPI.UNIT_BOOLEAN and value is False else "PASS"
        return result == "PASS", result, f"{name} {value}"


class FakeConfigTeensy:
    def __init__(self, current):
        self.current = current
        self.calls = []

    def bond_config_get(self):
        return {"success": True, "method": "bond_config_get", "result": dict(self.current)}

    def bond_config_set(self, vbat, vdut, battemu, name):
        self.calls.append(("bond_config_set", vbat, vdut, battemu, name))
        return {"success": True, "method": "bond_config_set", "result": {}}

    def reboot(self):
        self.calls.append("reboot")
        return {"success": True, "method": "reboot", "result": {}}

    def close(self):
        self.calls.append("close")


def run_prog040(answers, current=None, name="LINE2"):
    """Run PROG040_config with the operator pressing the buttons in answers (None: timeout)"""
    from public.prism.scripts.example.BOND_v0 import bond_P00xx as prog_module
    item = prog_module.bond_P00xx.__new__(prog_module.bond_P00xx)
    item.logger = logging.getLogger("test.prog040")
    item.teensy = FakeConfigTeensy(current or {"vbat_shunt_mohm": 200, "vdut_shunt_mohm": 200,
                                               "battemu_fitted": True,
                                               "name": "EXAMPLE"})
    item._bond_name = name
    item.bullets, item.prompts, item.ended = [], [], []
    answers = list(answers)

    def input_button(buttons, timeout=10):
        item.prompts.append(buttons)
        answer = answers.pop(0)
        if answer is None:
            return {"success": False, "button": None, "err": "Timeout"}
        return {"success": True, "button": answer, "err": None}

    ctx = types.SimpleNamespace(item=types.SimpleNamespace(prompt_timeout=1), record=FakeRecord())
    item.item_start = lambda: ctx
    item.item_end = lambda result=None: item.ended.append(result)
    item.log_bullet = item.bullets.append
    item.expect = lambda response: response
    item.input_button = input_button
    item.record = ctx.record
    item.PROG040_config()
    return item


def test_prog040_config_writes_answers_and_reboots():
    """[Happy] the operator's answers are written as the board config, then BOND reboots"""
    item = run_prog040([1, 1, 1, 0])  # 50, 50, Not fitted, Write
    assert item.teensy.calls == [("bond_config_set", 50, 50, False, "LINE2"), "reboot", "close"]
    assert item.prompts[0] == ["200 mOhm (current)", "50 mOhm"]
    assert item.prompts[2] == ["Fitted (current)", "Not fitted"]
    assert item.ended == [["PASS", "PASS", "PASS", "PASS"]]  # [Unhappy] "not fitted" was a FAIL
    assert ("battemu", "not fitted", ResultAPI.UNIT_STRING) in item.record.measurements
    assert ("bond_name", "LINE2", ResultAPI.UNIT_STRING) in item.record.measurements
    assert any("name LINE2 (was EXAMPLE)" in b for b in item.bullets)


def test_prog040_config_without_name_writes_nothing():
    """[Unhappy] a script without the "name" driver argument must not write a config"""
    item = run_prog040([], name=None)
    assert item.teensy.calls == []
    assert item.ended == [ResultAPI.RECORD_RESULT_INTERNAL_ERROR]


@pytest.mark.parametrize("answers", [[0, 0, 0, 1], [0, None], [None]])
def test_prog040_config_cancel_or_timeout_writes_nothing(answers):
    """[Unhappy] a cancel or a prompt timeout must not write a board config"""
    item = run_prog040(answers)
    assert item.teensy.calls == []
    assert item.ended == [ResultAPI.RECORD_RESULT_FAIL]


def test_read_avg_default_is_one_sample():
    """[Happy] vbat_read()/vdut_read() send avg=1, as before averaging was added"""
    rpc = FakeRPC()
    bond = make_bond(rpc=rpc)
    assert bond.vbat_read()["success"]
    assert bond.vdut_read()["success"]
    assert rpc.calls[-2:] == [("vbat_read", (1,)), ("vdut_read", (1,))]


def test_read_avg_is_passed_to_bond():
    """[Happy] averaging for a PWM load"""
    rpc = FakeRPC()
    bond = make_bond(rpc=rpc)
    assert bond.vbat_read(avg=64)["success"]
    assert bond.vdut_read(512)["success"]
    assert rpc.calls[-2:] == [("vbat_read", (64,)), ("vdut_read", (512,))]


def test_spi_xfer_sends_hex_mode_and_bit_order():
    """[Happy] AD9833 style write, mode 2, MSB first"""
    rpc = FakeRPC(results={"spi_xfer": {"rx": "0000"}})
    bond = make_bond(rpc=rpc)
    response = bond.spi_xfer(bytes([0x21, 0x00]), mode=2)
    assert response["success"]
    assert response["result"]["rx"] == "0000"
    assert rpc.calls[-1] == ("spi_xfer", (b"2100", 2, False))


def test_spi_xfer_defaults_and_list_input():
    """[Happy] mode 0 MSB first by default, a list of ints is accepted"""
    rpc = FakeRPC()
    bond = make_bond(rpc=rpc)
    assert bond.spi_xfer([0xab], lsb_first=True)["success"]
    assert rpc.calls[-1] == ("spi_xfer", (b"ab", 0, True))


@pytest.mark.parametrize("tx, mode", [
    (b"", 0),                                   # nothing to send
    (bytes(A4401_BOND.SPI_XFER_MAX_BYTES + 1), 0),  # past the firmware limit
    (b"\x00", 4),                               # no such mode
    (b"\x00", -1),
])
def test_spi_xfer_bad_args_not_sent(tx, mode):
    """[Sad] bad length or mode fails without calling BOND"""
    rpc = FakeRPC()
    bond = make_bond(rpc=rpc)
    response = bond.spi_xfer(tx, mode=mode)
    assert not response["success"]
    assert response["method"] == "spi_xfer"
    assert all(c[0] != "spi_xfer" for c in rpc.calls)


def test_spi_xfer_max_length_is_sent():
    """[Edge] 64 bytes is allowed"""
    rpc = FakeRPC()
    bond = make_bond(rpc=rpc)
    assert bond.spi_xfer(bytes(range(64)))["success"]
    assert rpc.calls[-1][1][0] == bytes(range(64)).hex().encode()


@pytest.mark.parametrize("text", [
    '{"1": {"gpo_mv": 3300, "gpi_mv": 1000, "2": {"mode": "ADC", "port": "6"}, '
    '"2": {"mode": "GPI", "port": "0"}}}',
    '{"1": {"gpo_mv": 3300, "gpi_mv": 1000, "2": {"mode": "ADC", "port": "6"}}, '
    '"1": {"gpo_mv": 3300, "gpi_mv": 1000, "3": {"mode": "GPI", "port": "0"}}}',
])
def test_load_config_rejects_duplicate_keys(tmp_path, text):
    """[Unhappy] a repeated pin or header number silently dropped the earlier entry"""
    path = tmp_path / "hdr._json"
    path.write_text("// comment line\n" + text)
    assert not make_bond()._load_config(str(path))


def test_cli_without_command_fails(monkeypatch):
    """[Unhappy] no command ran a full init, then logged Success and exited 0"""
    fake = types.ModuleType("A4401_BOND")
    fake.A4401_BOND = FakeCliBond
    FakeCliBond.closed = False
    monkeypatch.setitem(sys.modules, "A4401_BOND", fake)
    monkeypatch.setattr(sys, "argv", ["A4401_BOND_cli.py", "-p", "x"])
    with pytest.raises(SystemExit) as e:
        runpy.run_path(CLI, run_name="__main__")
    assert e.value.code == 2
    assert not FakeCliBond.closed  # BOND was never opened


class FakeConnection:
    """Stands in for the simple_rpc serial port, records the read timeouts set"""

    def __init__(self):
        self.timeouts = []
        self.closed = False

    @property
    def timeout(self):
        return self.timeouts[-1] if self.timeouts else None

    @timeout.setter
    def timeout(self, value):
        self.timeouts.append(value)

    def close(self):
        self.closed = True


class ClosingRPC(FakeRPC):
    """Records that the port was closed, close_raises is raised by close()"""

    def __init__(self, close_raises=None, **kwargs):
        super().__init__(**kwargs)
        self._connection = FakeConnection()
        self.close_raises = close_raises
        self.closed = False

    def close(self):
        self.closed = True
        if self.close_raises:
            raise self.close_raises


@pytest.mark.parametrize("close_raises", [None, OSError("port gone")])
def test_rpc_timeout_closes_port(close_raises):
    """[Unhappy] a BOND that stopped answering blocked the RPC forever, and a late answer
    must not be read as the answer to a later RPC"""
    rpc = ClosingRPC(close_raises=close_raises,
                     raises={"vbat_read": SerialTimeoutException("no answer")})
    bond = make_bond(rpc=rpc)
    r = bond.vbat_read()
    assert r["success"] is False and "no answer" in r["result"]["error"]
    assert rpc._connection.timeouts == [A4401_BOND.RPC_TIMEOUT_S]
    assert rpc.closed and bond.rpc is None
    assert "closed after vbat_read timed out" in r["result"]["error"]
    r = bond.version()
    assert r["success"] is False
    assert r["result"]["error"].startswith("not connected, ")
    assert "closed after vbat_read timed out" in r["result"]["error"]
    assert rpc.names() == ["vbat_read"]  # version() never reached the port


@pytest.mark.parametrize("stop", [TestItemStopped, KeyboardInterrupt])
@pytest.mark.parametrize("left, closed", [
    (b'result": 1}\0', False),  # [Unhappy] the next call returned this answer as its own
    (b'result"', True),  # [Edge] the rest never comes, the port can't be used again
])
def test_stopped_call_leaves_no_answer_in_the_port(stop, left, closed):
    rpc = ClosingRPC(raises={"vbat_read": stop()})
    port = io.BytesIO(left + (b"" if closed else b"next"))

    def read(size):
        data = port.read(size)
        if not data:
            raise SerialTimeoutException("no answer")
        return data

    rpc._connection.read = read
    dev = make_bond(rpc=rpc)
    with pytest.raises(stop):  # the item still stops
        dev.vbat_read()
    assert rpc.closed == closed and (dev.rpc is None) == closed
    assert port.read() == (b"" if closed else b"next")
    if closed:
        assert "closed after vbat_read was stopped" in dev.version()["result"]["error"]


def test_struct_error_is_a_failed_response():
    """[Unhappy] a short or bad value raised struct.error into the test script"""
    bond = make_bond(rpc=FakeRPC(raises={"vbat_read": struct.error("unpack requires")}))
    assert bond.vbat_read()["success"] is False


def test_read_adc_timeout_covers_sampling():
    """[Edge] a long read_adc must not time out"""
    rpc = FakeRPC()
    rpc._connection = FakeConnection()
    bond = make_bond(rpc=rpc)
    assert bond.read_adc(14, 1000, 50)["success"]
    assert bond.version()["success"]
    assert rpc._connection.timeouts == [A4401_BOND.RPC_TIMEOUT_S + 50.0,
                                        A4401_BOND.RPC_TIMEOUT_S]


def test_short_read_raises_timeout():
    """[Unhappy] with a timeout, simple_rpc looped forever on a string answer that never ends"""
    connection = serial.serial_for_url("loop://", timeout=0.05)
    bond_module._raise_on_short_read(connection)
    connection.write(b"ok\0")
    assert simple_rpc_io.read_byte_string(connection) == b"ok"
    connection.write(b"no end")
    with pytest.raises(SerialTimeoutException):
        simple_rpc_io.read_byte_string(connection)
    connection.write(b"\x01")
    with pytest.raises(SerialTimeoutException):
        simple_rpc_io.read(connection, "<", "H", "I")
    connection.close()


class FakeInterface:
    """Stands in for simple_rpc Interface, opening fails on port 'bad'"""

    def __init__(self, port, autoconnect=True):
        assert not autoconnect
        self.port = port
        self._connection = FakeConnection()
        self._connection.read = lambda size=1: b""
        self.open_timeout = None

    def open(self):
        self.open_timeout = self._connection.timeout
        if self.port == "bad":
            raise IOError("could not open device")


def test_connect_sets_read_timeout(monkeypatch):
    monkeypatch.setattr(bond_module, "Interface", FakeInterface)
    bond = A4401_BOND("good", loggerIn=logging.getLogger("test.bond"))
    assert bond.connect()
    assert bond.rpc.open_timeout == A4401_BOND.RPC_TIMEOUT_S
    with pytest.raises(SerialTimeoutException):
        bond.rpc._connection.read(1)


def test_connect_failure_closes_port(monkeypatch):
    """[Unhappy]"""
    opened = []
    monkeypatch.setattr(bond_module, "Interface",
                        lambda *a, **k: opened.append(FakeInterface(*a, **k)) or opened[-1])
    bond = A4401_BOND("bad", loggerIn=logging.getLogger("test.bond"))
    assert not bond.connect()
    assert bond.rpc is None
    assert opened[0]._connection.closed


def test_connect_clears_closed_reason(monkeypatch):
    """[Happy] after a timeout, opening the driver again gives a working connection"""
    rpc = ClosingRPC(raises={"vbat_read": SerialTimeoutException("no answer")})
    bond = make_bond(rpc=rpc)
    assert not bond.vbat_read()["success"]
    monkeypatch.setattr(bond_module, "Interface", FakeInterface)
    assert bond.connect()
    assert bond._closed_reason is None


class TextConnection:
    """Serial port of a Teensy that sends start, and then prints text all the time"""
    timeout = exclusive = None

    def __init__(self, start=b""):
        self.data = itertools.chain(start, itertools.cycle(b"adc 512\r\n"))
        self.stop = time.monotonic() + 3
        self.closed = False

    def open(self):
        pass

    def write(self, data):
        pass

    def read(self, size=1):
        assert time.monotonic() < self.stop, "still reading"
        return bytes(itertools.islice(self.data, size))

    def close(self):
        self.closed = True


def open_text_connection(monkeypatch, connection, timeout_s):
    """_open_rpc() with the real simple_rpc on connection"""
    def make_interface(port, autoconnect):
        rpc = Interface("loop://", autoconnect=autoconnect)
        rpc._connection = connection
        return rpc

    monkeypatch.setattr(simple_rpc_module, "sleep", lambda seconds: None)  # the wait after open
    monkeypatch.setattr(bond_module, "Interface", make_interface)
    return bond_module._open_rpc("port", timeout_s)


def test_open_rpc_gives_up_on_a_sketch_that_prints_text(monkeypatch):
    """[Unhappy] every read got its byte, so the read timeout did not help, and loading a script
    hung forever"""
    connection = TextConnection()
    with pytest.raises(SerialTimeoutException):
        open_text_connection(monkeypatch, connection, 0.05)
    assert connection.closed


def test_open_rpc_time_limit_is_only_for_the_handshake(monkeypatch):
    """[Edge] later reads only have the read timeout"""
    handshake = b"simpleRPC\0\x03\0\0<H\0s:;version: test.\0\0"
    rpc = open_text_connection(monkeypatch, TextConnection(handshake), 0.05)
    assert list(rpc.device["methods"]) == ["version"]
    time.sleep(0.1)
    assert rpc._connection.read(3) == b"adc"


class OldFirmwareRPC(FakeRPC):
    """A BOND running firmware 0.0.1"""

    def call_method(self, name, *args):
        if name == "version":
            self.calls.append((name, args))
            return json.dumps({"success": True, "method": name, "result": {"version": "0.0.1"}})
        return super().call_method(name, *args)


def test_init_records_firmware_mismatch():
    """[Unhappy] the firmware version was only in the log"""
    bond = make_bond(rpc=OldFirmwareRPC())
    assert not bond.init()
    assert bond.fw_mismatch == "0.0.1"
    assert make_bond().fw_mismatch is None


def test_hwdrv_notice_names_firmware_mismatch(fake_udev, monkeypatch):
    """[Unhappy] a BOND with old firmware only gave 'no BOND found', or one BOND fewer"""
    monkeypatch.setattr(FakeHwdrvBond, "fw_mismatch", None, raising=False)
    monkeypatch.setattr(FakeHwdrvBond, "my_version", FW_VERSION, raising=False)
    original_init = FakeHwdrvBond.init

    def init(self):
        if self.port == "/dev/ttyACM8":
            self.fw_mismatch = "0.0.1"
            return False
        return original_init(self)

    monkeypatch.setattr(FakeHwdrvBond, "init", init)
    fake_udev += [FakeUdevDevice("/dev/ttyACM1", "/usb3/3-2.1"),
                  FakeUdevDevice("/dev/ttyACM8", "/usb3/3-2.8"),
                  FakeUdevDevice("/dev/ttyACM9", "/usb3/3-2.9")]
    num, _, _ = hwdrv_module.HWDriver().discover_channels(BOND_ARGS)
    assert num == 1
    fw = [n for n in fake_udev.notices if "firmware" in n]
    assert len(fw) == 1  # not for ACM9, which failed for another reason
    assert "/dev/ttyACM8" in fw[0] and "0.0.1" in fw[0] and FW_VERSION in fw[0]
    assert "bond_update_0.scr" in fw[0]
    assert fake_udev.notice_types == [NOTICE_TYPE.ERROR, NOTICE_TYPE.NORMAL]  # fw, and Found 1


# ---- arguments simple_rpc can't encode --------------------------------------------------------

class WireConnection:
    """Serial port of a real simple_rpc Interface, records the bytes sent to BOND"""
    timeout = None

    def __init__(self):
        self.sent = b""
        self.answer = b'{"success": true, "method": "x", "result": {}}\0'

    def write(self, data):
        self.sent += data

    def read(self, size=1):
        data, self.answer = self.answer[:size], self.answer[size:]
        return data


def make_wire_bond(*methods):
    """BOND with the real simple_rpc encoder, methods are (index, simpleRPC definition)"""
    rpc = Interface("loop://", autoconnect=False)
    rpc._connection = WireConnection()
    for index, line in methods:
        method = parse_line(index, line)
        rpc.device["methods"][method["name"]] = method
    return make_bond(rpc=rpc), rpc._connection


@pytest.mark.parametrize("mv", [70000, -1, None, "3V3", float("inf")])
def test_bad_argument_sends_nothing(mv):
    """[Unhappy] simple_rpc had already sent the method number, BOND then took the first bytes of
    the next RPC, often the safety reset(), as the argument"""
    bond, connection = make_wire_bond((7, b"s: H;vdut_set: Set VDUT voltage mV"))
    r = bond.vdut_set(mv)
    assert r["success"] is False and r["method"] == "vdut_set" and r["result"]["error"]
    assert connection.sent == b""
    assert bond.rpc is not None  # the port stays open


def test_good_arguments_are_sent_once():
    """[Happy] numbers, text, lists and booleans pass the check, and are sent as before"""
    bond, connection = make_wire_bond(
        (7, b"s: H;vdut_set: x"), (8, b"s: h s ? [h];mixed: x"))
    assert bond.vdut_set(3000)["success"]
    assert connection.sent == b"\x07\xb8\x0b"
    bond, connection = make_wire_bond((8, b"s: h s ? [h];mixed: x"))
    assert bond._call("mixed", -2, b"V5V", True, [1, 2])["success"]
    assert connection.sent == b"\x08\xfe\xffV5V\0\x01\x02\0\x01\0\x02\0"


# ---- another jig's BOND, and why init() failed ------------------------------------------------

@pytest.mark.parametrize("config, name, other", [
    ({"name": "JIG-B"}, "JIG-A", True),   # [Unhappy] reported as a BOND to update
    ({"name": "JIG-A"}, "JIG-A", False),
    ({"name": "JIG-B"}, A4401_BOND.NAME_ALL, False),
    ({"name": "JIG-B"}, None, False),
    ({"vbat_shunt_mohm": 200}, "JIG-A", False),          # before 0.4.0, no name
    ({"error": "invalid method name"}, "JIG-A", False),  # before the board config
])
def test_init_other_firmware_checks_the_name_first(config, name, other):
    """[Unhappy] each kind of jig can have its own firmware version, a BOND of another jig must
    not raise the 'update it' notice"""
    bond = make_bond(rpc=OldFirmwareRPC(results={"bond_config_get": config}))
    bond._name = name
    assert not bond.init()
    assert bond.name_mismatch == ("JIG-B" if other else None)
    assert bond.fw_mismatch == (None if other else "0.0.1")
    assert "reset" not in bond.rpc.names()
    if other:
        assert "JIG-B" in bond.config_summary()


@pytest.mark.parametrize("name", ["JIG-A", A4401_BOND.NAME_ALL, None])
def test_init_teensy_that_is_not_a_bond(name):
    """[Unhappy] every load reported a teensy4 jig controller on the same computer as a BOND to
    update, and bond_update_0.scr skips it"""
    rpc = OldFirmwareRPC(results={"bond_config_get": {"error": "invalid method name"}})
    del rpc.device["methods"]["bist_voltage"]
    bond = make_bond(rpc=rpc)
    bond._name = name
    assert not bond.init()
    assert bond.fw_mismatch is None and bond.name_mismatch is None and bond.init_error is None
    assert rpc.names() == ["version"]


def test_init_error_header_file():
    """[Unhappy] the reason was only in the log"""
    bond = make_bond(header_def="nope._json")
    assert not bond.init()
    assert "nope._json" in bond.init_error
    bond._header_def_filename = HDR_DEF
    assert bond.init() and bond.init_error is None


@pytest.mark.parametrize("method, result, text", [
    ("status", {"setup_fail_code": 64}, "setup_fail_code 64"),
    ("status", {"error": "x"}, "status"),
    ("init_gpio", {"error": "x"}, "jig closed GPIO"),
    ("bond_max_hdr_init", {"error": "x"}, "MAX11311"),
    ("bist_voltage", {"pass": False}, "bist_voltage V6V"),
    ("bist_voltage", {"error": "x"}, "bist_voltage V6V"),
    ("reset", {"error": "x"}, "reset"),
])
def test_init_error_names_the_failed_step(method, result, text):
    class FailingRPC(FakeRPC):
        def call_method(self, name, *args):
            if name == method:
                return json.dumps({"success": "error" not in result, "method": name,
                                   "result": result})
            return super().call_method(name, *args)

    bond = make_bond(rpc=FailingRPC())
    assert not bond.init()
    assert text in bond.init_error


def test_hwdrv_notice_says_why_a_bond_failed(fake_udev, monkeypatch):
    """[Unhappy] only 'no BOND named EXAMPLE found', for a BOND that is there with that name"""
    monkeypatch.setattr(FakeHwdrvBond, "init_error", "setup_fail_code 64", raising=False)
    fake_udev += [FakeUdevDevice("/dev/ttyACM9", "/usb3/3-2.9"),
                  FakeUdevDevice("/dev/ttyACM7", "/usb3/3-2.7")]  # another name, no notice
    num, _, _ = hwdrv_module.HWDriver().discover_channels(BOND_ARGS)
    assert num == -1
    failed = [n for n in fake_udev.notices if "failed" in n]
    assert len(failed) == 1
    assert "BOND /dev/ttyACM9 failed: setup_fail_code 64" in failed[0]
    assert fake_udev.notice_types == [NOTICE_TYPE.ERROR] * 2  # failed, and no BOND found


@pytest.mark.parametrize("gpio", [6, None])
def test_hwdrv_play_is_none_without_jig_detect(fake_udev, monkeypatch, gpio):
    """[Unhappy] with JIG_CLOSE_GPIO None play returned None forever, the script never started"""
    monkeypatch.setattr(FakeHwdrvBond, "JIG_CLOSE_GPIO", gpio)
    fake_udev.append(FakeUdevDevice("/dev/ttyACM2", "/usb3/3-2.4"))
    _, _, drivers = hwdrv_module.HWDriver().discover_channels(BOND_ARGS)
    assert (drivers[0]["play"] is None) == (gpio is None)


@pytest.mark.parametrize("args", [{"target": "EXAMPLE"}, {"target": "BOND_ALL"}, {"name": "NEW"}])
def test_update_hwdrv_skips_a_teensy_that_is_not_a_bond(fake_update_udev, args):
    """[Unhappy] a teensy4 jig controller counted as a BOND named EXAMPLE, and got the BOND
    firmware"""
    fake_update_udev += [FakeUdevDevice("/dev/ttyACM4", "/usb3/3-2.1"),
                         FakeUdevDevice("/dev/ttyACM6", "/usb3/3-2.6")]
    num, _, drivers = update_module.HWDriver().discover_channels(args)
    assert num == 1 and drivers[0]["port"] == "/dev/ttyACM6"
    assert FakeUpdateBond.closed == ["/dev/ttyACM4"]


def test_update_hwdrv_skips_a_bond_that_stopped_answering(fake_update_udev, monkeypatch):
    """[Edge] bond_config_get timed out, which closes the port and clears rpc"""
    def bond_config_get(self):
        self.rpc = None
        return {"success": False, "result": {"error": "no answer"}}

    monkeypatch.setattr(FakeUpdateBond, "bond_config_get", bond_config_get)
    fake_update_udev.append(FakeUdevDevice("/dev/ttyACM1", "/usb3/3-2.1"))
    num, _, _ = update_module.HWDriver().discover_channels(EXAMPLE_TARGET)
    assert num == -1


# ---- current over range -----------------------------------------------------------------------

@pytest.mark.parametrize("read", ["vdut", "vbat"])
@pytest.mark.parametrize("shunt, ima, ok", [
    (200.0, 400.0, True),
    (200.0, 409.6, False),    # [Unhappy] the highest reading was returned as a good one
    (200.0, -409.6, False),   # VBAT can sink current
    (210.5, 389.2, False),    # the calibrated shunt moves the full scale
    (200.0, 407.9, True),
    (470 / 0.901, 156.219, False),   # [Unhappy] the highest readings of BOND with these shunts,
    (1000 / 0.98, 79.559, False),    # it rounds the calibration, they were returned as good
    (563 / 1.101, 159.149, False),   # the largest difference, 1.05 mA
    (50.4, 990.0, True),
    (50.4, 999.97, False),    # the firmware's 1 A current range
    (0, 409.6, True),         # not calibrated, can't be checked
    (None, 409.6, True),      # init() not called
])
def test_read_current_over_range_is_an_error(read, shunt, ima, ok):
    """[Unhappy] a max limit above the range could never fail"""
    result = {"v": 3.0, "ima": ima}
    bond = make_bond(rpc=FakeRPC(results={f"{read}_read": result}))
    if shunt is not None:
        bond.config = {f"{read}_shunt_cal_mohm": shunt}
    r = getattr(bond, f"{read}_read")()
    assert r["success"] is ok and r["method"] == f"{read}_read"
    if ok:
        assert r["result"] == result
    else:
        assert "current over range" in r["result"]["error"]
        assert r["result"]["v"] == 3.0  # the voltage is good, a test may only need that


def test_read_error_is_passed_on():
    """[Unhappy] a failed read has no current to check"""
    bond = make_bond(rpc=FakeRPC(results={"vdut_read": {"error": "avg must be"}}))
    bond.config = {"vdut_shunt_cal_mohm": 200.0}
    assert bond.vdut_read(3)["result"] == {"error": "avg must be"}
