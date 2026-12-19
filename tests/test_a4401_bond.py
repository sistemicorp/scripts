"""Tests for public/prism/drivers/A4401_BOND (BOND driver, CLI and hwdrv).

Run from the scripts repo root: python -m pytest tests
No BOND hardware is used, the simpleRPC link is replaced with a fake.
"""
import json
import logging
import os
import re
import runpy
import struct
import sys
import types

import pytest
import serial
from serial import SerialException, SerialTimeoutException
from simple_rpc import io as simple_rpc_io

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
        self.device = {"methods": {"version": {}, "status": {}}}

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
    assert make_bond().list() == ["version", "status"]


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
    """Stands in for A4401_BOND in the hwdrv, init fails on /dev/ttyACM9."""
    closed = []

    def __init__(self, port, loggerIn=None, header_def_filename=None):
        self.port = port

    def init(self):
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
    devices = []
    context = types.SimpleNamespace(list_devices=lambda subsystem: devices)
    monkeypatch.setattr(hwdrv_module.pyudev, "Context", lambda: context)
    monkeypatch.setattr(hwdrv_module, "A4401_BOND", FakeHwdrvBond)
    monkeypatch.setattr(hwdrv_module, "pub_notice", lambda *a, **k: None)
    FakeHwdrvBond.closed = []
    return devices


def test_hwdrv_discovers_and_orders_by_usb_path(fake_udev):
    fake_udev += [FakeUdevDevice("/dev/ttyACM2", "/usb3/3-2.4"),
                  FakeUdevDevice("/dev/ttyACM1", "/usb3/3-2.1"),
                  FakeUdevDevice("/dev/ttyS0", "/serial")]
    num, driver_type, drivers = hwdrv_module.HWDriver().discover_channels("hdr._json")
    assert num == 2 and driver_type == "A4401_BOND"
    assert [(d["id"], d["port"]) for d in drivers] == [(0, "/dev/ttyACM1"), (1, "/dev/ttyACM2")]
    assert drivers[0]["unique_id"] == "uid-/dev/ttyACM1"


def test_hwdrv_skips_non_teensy_ports(fake_udev):
    """[Unhappy] a non-Teensy port hangs the simpleRPC handshake, it must not be opened"""
    stlink = FakeUdevDevice("/dev/ttyACM0", "/usb3/3-2.3")
    stlink.find_parent = lambda *a: types.SimpleNamespace(
        attributes={"manufacturer": b"STMicroelectronics"})
    fake_udev.append(stlink)
    num, _, _ = hwdrv_module.HWDriver().discover_channels("hdr._json")
    assert num == -1 and FakeHwdrvBond.closed == []


def test_hwdrv_init_failure_closes_port(fake_udev):
    """[Unhappy] a failed init left the serial port open, and none found returned 0"""
    fake_udev.append(FakeUdevDevice("/dev/ttyACM9", "/usb3/3-2.9"))
    num, _, drivers = hwdrv_module.HWDriver().discover_channels("hdr._json")
    assert num == -1 and drivers == []
    assert FakeHwdrvBond.closed == ["/dev/ttyACM9"]


# ---- firmware update (bond_update_0.scr) -------------------------------------------------------

from public.prism.drivers.A4401_BOND import hwdrv_A4401_BOND_update as update_module  # noqa: E402


class FakeUpdateBond:
    """Stands in for A4401_BOND in the update hwdrv, runs old firmware 0.1.0,
    connect fails on /dev/ttyACM9."""
    closed = []

    def __init__(self, port, loggerIn=None, header_def_filename=None):
        self.port = port

    def connect(self):
        return self.port != "/dev/ttyACM9"

    def init(self, *a, **k):
        raise AssertionError("the update hwdrv must not call init(), it checks the version")

    def version(self):
        return {"success": True, "result": {"version": "0.1.0"}}

    def unique_id(self):
        return {"success": True, "result": {"unique_id": "uid-" + self.port}}

    def close(self):
        FakeUpdateBond.closed.append(self.port)


@pytest.fixture
def fake_update_udev(monkeypatch):
    devices = []
    context = types.SimpleNamespace(list_devices=lambda subsystem: devices)
    monkeypatch.setattr(hwdrv_module.pyudev, "Context", lambda: context)
    monkeypatch.setattr(update_module, "A4401_BOND", FakeUpdateBond)
    monkeypatch.setattr(update_module, "pub_notice", lambda *a, **k: None)
    FakeUpdateBond.closed = []
    return devices


def test_update_hwdrv_accepts_other_firmware_version(fake_update_udev):
    """[Unhappy] bond_update_0.scr used hwdrv_A4401_BOND, which refuses a BOND running another
    firmware version, so an old BOND could never be updated"""
    fake_update_udev += [FakeUdevDevice("/dev/ttyACM2", "/usb3/3-2.4"),
                         FakeUdevDevice("/dev/ttyACM1", "/usb3/3-2.1")]
    num, driver_type, drivers = update_module.HWDriver().discover_channels()
    assert num == 2 and driver_type == "A4401_BOND_UPDATE"
    assert [(d["id"], d["port"]) for d in drivers] == [(0, "/dev/ttyACM1"), (1, "/dev/ttyACM2")]
    assert drivers[0]["fw_version"] == "0.1.0"
    assert drivers[0]["unique_id"] == "uid-/dev/ttyACM1"
    assert "play" not in drivers[0]  # the jig does not need to be closed
    assert FakeUpdateBond.closed == []


def test_update_hwdrv_connect_failure_closes_port(fake_update_udev):
    """[Unhappy]"""
    fake_update_udev.append(FakeUdevDevice("/dev/ttyACM9", "/usb3/3-2.9"))
    num, _, drivers = update_module.HWDriver().discover_channels()
    assert num == -1 and drivers == []
    assert FakeUpdateBond.closed == ["/dev/ttyACM9"]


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
    (0, 50, True), (50, 1001, True), (50, 50, 1), ("50", 50, True), (True, 50, True),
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
    assert bond.bond_config_set(200, 50, False)["success"]
    assert ("bond_config_set", (200, 50, False)) in bond.rpc.calls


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

    def bond_config_set(self, vbat, vdut, battemu):
        FakeCliConfigBond.calls.append(("bond_config_set", vbat, vdut, battemu))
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


@pytest.mark.parametrize("argv, expected", [
    (["bond_config_set", "--vbat-shunt-mohm", "200", "--vdut-shunt-mohm", "50",
      "--battemu-fitted", "0"], ["connect", ("bond_config_set", 200, 50, False), "reboot"]),
    (["bond_config_jig_set", "--jig-check", "2"],
     ["connect", ("bond_config_jig_set", 2), "reboot"]),
    (["status"], ["connect", "status"]),
    (["pd_status"], ["connect", "pd_status"]),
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

    def bond_config_set(self, vbat, vdut, battemu):
        self.calls.append(("bond_config_set", vbat, vdut, battemu))
        return {"success": True, "method": "bond_config_set", "result": {}}

    def reboot(self):
        self.calls.append("reboot")
        return {"success": True, "method": "reboot", "result": {}}

    def close(self):
        self.calls.append("close")


def run_prog040(answers, current=None):
    """Run PROG040_config with the operator pressing the buttons in answers (None: timeout)"""
    from public.prism.scripts.example.BOND_v0 import bond_P00xx as prog_module
    item = prog_module.bond_P00xx.__new__(prog_module.bond_P00xx)
    item.logger = logging.getLogger("test.prog040")
    item.teensy = FakeConfigTeensy(current or {"vbat_shunt_mohm": 200, "vdut_shunt_mohm": 200,
                                               "battemu_fitted": True})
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
    assert item.teensy.calls == [("bond_config_set", 50, 50, False), "reboot", "close"]
    assert item.prompts[0] == ["200 mOhm (current)", "50 mOhm"]
    assert item.prompts[2] == ["Fitted (current)", "Not fitted"]
    assert item.ended == [["PASS", "PASS", "PASS"]]  # [Unhappy] "not fitted" was a FAIL
    assert ("battemu", "not fitted", ResultAPI.UNIT_STRING) in item.record.measurements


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
    notices = []
    monkeypatch.setattr(hwdrv_module, "pub_notice", lambda msg, **k: notices.append(msg))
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
    num, _, _ = hwdrv_module.HWDriver().discover_channels("hdr._json")
    assert num == 1
    fw = [n for n in notices if "firmware" in n]
    assert len(fw) == 1  # not for ACM9, which failed for another reason
    assert "/dev/ttyACM8" in fw[0] and "0.0.1" in fw[0] and FW_VERSION in fw[0]
    assert "bond_update_0.scr" in fw[0]
