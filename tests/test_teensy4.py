"""Tests for public/prism/drivers/teensy4 (Teensy4 driver, CLI and hwdrv).

Run from the scripts repo root: python -m pytest tests
No Teensy hardware is used, the simpleRPC link is replaced with a fake.
"""
import io
import itertools
import json
import logging
import os
import runpy
import struct
import sys
import threading
import time
import types

import pytest
import serial
from serial import SerialException, SerialTimeoutException
from simple_rpc import Interface, io as simple_rpc_io, simple_rpc as simple_rpc_module
from simple_rpc.protocol import parse_line

from core.const import NOTICE_TYPE
from core.test_item import TestItemStopped
from public.prism.drivers.teensy4 import Teensy4 as teensy_module
from public.prism.drivers.teensy4 import hwdrv_teensy4 as hwdrv_module
from public.prism.drivers.teensy4 import hwdrv_teensy4_update as update_module
from public.prism.drivers.teensy4.Teensy4 import Teensy4

CLI = os.path.join(os.path.dirname(teensy_module.__file__), "Teensy4_cli.py")
FW_VERSION = Teensy4(None).my_version


class FakeRPC:
    """Stands in for simple_rpc Interface, answers every method with success."""

    def __init__(self, results=None, raises=None):
        self.calls = []
        self.results = results or {}
        self.raises = raises or {}
        self.device = {"methods": {"version": {}, "read_gpio": {}}}
        self.lock_held = []

    def call_method(self, name, *args):
        self.calls.append((name, args))
        if name in self.raises:
            raise self.raises[name]
        result = dict(self.results.get(name, {}))
        if name == "version":
            result = {"version": FW_VERSION}
        success = "error" not in result
        return json.dumps({"success": success, "method": name, "result": result})

    def close(self):
        pass


def make_teensy(rpc=None):
    t = Teensy4("/dev/null", loggerIn=logging.getLogger("test.teensy4"))
    t.rpc = rpc or FakeRPC()
    return t


def test_version_file_is_the_sketch_version():
    """[Edge] Python read a second copy of version.h in the vendored libraries"""
    assert Teensy4._version_file.endswith("server/teensy4_server/version.h")
    assert os.path.exists(Teensy4._version_file)


def test_init_sets_indicators_as_outputs():
    t = make_teensy()
    assert t.init()
    inits = [c[1] for c in t.rpc.calls if c[0] == "init_gpio"]
    assert inits == [(20, b"OUTPUT"), (21, b"OUTPUT"), (22, b"OUTPUT")]


def test_init_indicator_none(monkeypatch):
    """[Edge] a None indicator raised TypeError (None < 0)"""
    t = make_teensy()
    monkeypatch.setitem(t.TEST_INDICATORS, "other", {"gpio": None, "active_high": True})
    assert t.init()
    t.show_pass_fail(o=True)
    assert all(c[1][0] != None for c in t.rpc.calls if c[0] == "write_gpio")  # noqa: E711


@pytest.mark.parametrize("gpio", [42, -1])
def test_init_indicator_invalid(monkeypatch, gpio):
    """[Unhappy]"""
    t = make_teensy()
    monkeypatch.setitem(t.TEST_INDICATORS, "pass", {"gpio": gpio, "active_high": True})
    assert not t.init()


def test_init_gpio_failure_fails_init():
    """[Unhappy] init_gpio answers were ignored"""
    t = make_teensy(FakeRPC(results={"init_gpio": {"error": "bad pin"}}))
    assert not t.init()


def test_jig_close_check_invalid_gpio(monkeypatch):
    """[Unhappy] the range check was MIN < x > MAX"""
    t = make_teensy()
    for gpio, ok in ((42, False), (-1, False), (6, True)):
        monkeypatch.setattr(t, "JIG_CLOSE_GPIO", gpio)
        assert t._jig_close_check() is ok


@pytest.mark.parametrize("state, closed", [(0, True), (1, False)])
def test_jig_closed_detect(monkeypatch, state, closed):
    t = make_teensy(FakeRPC(results={"read_gpio": {"state": state}}))
    monkeypatch.setattr(t, "JIG_CLOSE_GPIO", 6)
    assert t.jig_closed_detect() is closed


def test_jig_closed_detect_uses_lock(monkeypatch):
    """[Edge] the player thread called the RPC without the lock, interleaving test RPCs"""
    t = make_teensy(FakeRPC(results={"read_gpio": {"state": 1}}))
    monkeypatch.setattr(t, "JIG_CLOSE_GPIO", 6)
    t._lock.acquire()
    done = threading.Event()
    threading.Thread(target=lambda: (t.jig_closed_detect(), done.set()), daemon=True).start()
    assert not done.wait(0.2)
    t._lock.release()
    assert done.wait(2)


@pytest.mark.parametrize("args, levels", [
    ({"p": True}, [(20, True), (21, False), (22, False)]),
    ({"f": True}, [(20, False), (21, True), (22, False)]),
    ({}, [(20, False), (21, False), (22, False)]),
])
def test_show_pass_fail(args, levels):
    t = make_teensy()
    t.show_pass_fail(**args)
    assert [c[1] for c in t.rpc.calls if c[0] == "write_gpio"] == levels


def test_show_pass_fail_active_low(monkeypatch):
    t = make_teensy()
    monkeypatch.setitem(t.TEST_INDICATORS, "pass", {"gpio": 20, "active_high": False})
    t.show_pass_fail(p=True)
    assert t.rpc.calls[0] == ("write_gpio", (20, False))


def test_serial_error_is_a_failed_response():
    """[Unhappy] a USB unplug raised SerialException into the test script"""
    t = make_teensy(FakeRPC(raises={"read_adc": SerialException("unplugged")}))
    r = t.read_adc(14)
    assert r["success"] is False and "unplugged" in r["result"]["error"]


def test_init_gpio_invalid_mode():
    """[Unhappy] the error used a 'value' key"""
    r = make_teensy().init_gpio(5, "FOO")
    assert r["success"] is False and "error" in r["result"]


def test_jig_reset_when_closed():
    """[Unhappy]"""
    t = make_teensy()
    t.close()
    assert not t.jig_reset()["success"]


def test_list_methods():
    """[Edge] list() used a missing attribute"""
    assert make_teensy().list() == ["version", "read_gpio"]


class FakeCliTeensy:
    def __init__(self, *args, **kwargs):
        pass

    def init(self):
        return True

    def read_gpio(self, pin):
        return {"success": pin != 99}

    def close(self):
        pass


@pytest.mark.parametrize("pin, code", [("99", 1), ("5", 0)])
def test_cli_exit_code(monkeypatch, pin, code):
    """[Unhappy] the CLI always exited 0"""
    fake = types.ModuleType("Teensy4")
    fake.Teensy4 = FakeCliTeensy
    monkeypatch.setitem(sys.modules, "Teensy4", fake)
    monkeypatch.setattr(sys, "argv", ["Teensy4_cli.py", "--port", "x", "read_gpio",
                                      "--pin-number", pin])
    with pytest.raises(SystemExit) as e:
        runpy.run_path(CLI, run_name="__main__")
    assert e.value.code == code


class FakeUdevDevice:
    def __init__(self, node, path, manufacturer=b"Teensyduino"):
        self.device_node = node
        self.device_path = path
        self.manufacturer = manufacturer

    def find_parent(self, subsystem, device_type):
        return types.SimpleNamespace(attributes={"manufacturer": self.manufacturer})


class FakeHwdrvTeensy:
    """Stands in for Teensy4 in the hwdrv, init fails on /dev/ttyACM9."""
    JIG_CLOSE_GPIO = None
    opened = []
    closed = []

    def __init__(self, port, loggerIn=None):
        self.port = port
        FakeHwdrvTeensy.opened.append(port)

    def init(self):
        return self.port != "/dev/ttyACM9"

    def unique_id(self):
        return {"success": True, "result": {"unique_id": "uid-" + self.port}}

    def close(self):
        FakeHwdrvTeensy.closed.append(self.port)

    def show_pass_fail(self, p=False, f=False, o=False):
        pass

    def jig_reset(self):
        pass


@pytest.fixture
def fake_udev(monkeypatch):
    devices = []
    context = types.SimpleNamespace(list_devices=lambda subsystem: devices)
    monkeypatch.setattr(hwdrv_module.pyudev, "Context", lambda: context)
    monkeypatch.setattr(hwdrv_module, "Teensy4", FakeHwdrvTeensy)
    monkeypatch.setattr(hwdrv_module, "pub_notice", lambda *a, **k: None)
    FakeHwdrvTeensy.opened = []
    FakeHwdrvTeensy.closed = []
    return devices


def test_hwdrv_only_opens_teensy_ports(fake_udev):
    """[Unhappy] every ttyACM was opened, a non-Teensy port hangs the simpleRPC handshake"""
    fake_udev += [FakeUdevDevice("/dev/ttyACM0", "/usb3/3-2.3", b"STMicroelectronics"),
                  FakeUdevDevice("/dev/ttyACM2", "/usb3/3-2.4"),
                  FakeUdevDevice("/dev/ttyACM1", "/usb3/3-2.1"),
                  FakeUdevDevice("/dev/ttyS0", "/serial")]
    num, driver_type, drivers = hwdrv_module.HWDriver().discover_channels()
    assert FakeHwdrvTeensy.opened == ["/dev/ttyACM2", "/dev/ttyACM1"]
    assert num == 2 and driver_type == "TEENSY4"
    assert [(d["id"], d["port"]) for d in drivers] == [(0, "/dev/ttyACM1"), (1, "/dev/ttyACM2")]
    assert drivers[0]["play"] is None


def test_hwdrv_init_failure_closes_port(fake_udev, monkeypatch):
    """[Unhappy] a failed init left the serial port open, and none found returned 0"""
    notice_types = []
    monkeypatch.setattr(hwdrv_module, "pub_notice", lambda *a, **k: notice_types.append(k["type"]))
    fake_udev.append(FakeUdevDevice("/dev/ttyACM9", "/usb3/3-2.9"))
    num, _, drivers = hwdrv_module.HWDriver().discover_channels("args ignored")
    assert num == -1 and drivers == []
    assert FakeHwdrvTeensy.closed == ["/dev/ttyACM9"]
    assert notice_types == [NOTICE_TYPE.ERROR]


def test_hwdrv_unique_id_failure_closes_port(fake_udev, monkeypatch):
    """[Unhappy]"""
    monkeypatch.setattr(FakeHwdrvTeensy, "unique_id",
                        lambda self: {"success": False, "result": {"error": "x"}})
    fake_udev.append(FakeUdevDevice("/dev/ttyACM1", "/usb3/3-2.1"))
    num, _, drivers = hwdrv_module.HWDriver().discover_channels()
    assert num == -1 and drivers == []
    assert FakeHwdrvTeensy.closed == ["/dev/ttyACM1"]


def test_cli_without_command_fails(monkeypatch):
    """[Unhappy] no command logged Success and exited 0"""
    fake = types.ModuleType("Teensy4")
    fake.Teensy4 = None  # the CLI must stop before it opens the Teensy
    monkeypatch.setitem(sys.modules, "Teensy4", fake)
    monkeypatch.setattr(sys, "argv", ["Teensy4_cli.py", "--port", "x"])
    with pytest.raises(SystemExit) as e:
        runpy.run_path(CLI, run_name="__main__")
    assert e.value.code == 2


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
    """[Unhappy] a Teensy that stopped answering blocked the RPC forever, and a late answer
    must not be read as the answer to a later RPC"""
    rpc = ClosingRPC(close_raises=close_raises,
                     raises={"read_gpio": SerialTimeoutException("no answer")})
    t = make_teensy(rpc)
    r = t.read_gpio(5)
    assert r["success"] is False and "no answer" in r["result"]["error"]
    assert rpc._connection.timeouts == [Teensy4.RPC_TIMEOUT_S]
    assert rpc.closed and t.rpc is None
    assert "closed after read_gpio timed out" in r["result"]["error"]
    r = t.version()
    assert r["success"] is False
    assert r["result"]["error"].startswith("not connected, ")
    assert "closed after read_gpio timed out" in r["result"]["error"]
    assert [c[0] for c in rpc.calls] == ["read_gpio"]  # version() never reached the port


@pytest.mark.parametrize("stop", [TestItemStopped, KeyboardInterrupt])
@pytest.mark.parametrize("left, closed", [
    (b'result": 1}\0', False),  # [Unhappy] the next call returned this answer as its own
    (b'result"', True),  # [Edge] the rest never comes, the port can't be used again
])
def test_stopped_call_leaves_no_answer_in_the_port(stop, left, closed):
    rpc = ClosingRPC(raises={"read_gpio": stop()})
    port = io.BytesIO(left + (b"" if closed else b"next"))

    def read(size):
        data = port.read(size)
        if not data:
            raise SerialTimeoutException("no answer")
        return data

    rpc._connection.read = read
    dev = make_teensy(rpc)
    with pytest.raises(stop):  # the item still stops
        dev.read_gpio(5)
    assert rpc.closed == closed and (dev.rpc is None) == closed
    assert port.read() == (b"" if closed else b"next")
    if closed:
        assert "closed after read_gpio was stopped" in dev.version()["result"]["error"]


def test_struct_error_is_a_failed_response():
    """[Unhappy] a short or bad value raised struct.error into the test script"""
    t = make_teensy(FakeRPC(raises={"read_adc": struct.error("unpack requires")}))
    assert t.read_adc(14)["success"] is False


def test_read_adc_timeout_covers_sampling():
    """[Edge] a long read_adc must not time out"""
    rpc = FakeRPC()
    rpc._connection = FakeConnection()
    t = make_teensy(rpc)
    assert t.read_adc(14, 1000, 50)["success"]
    assert t.version()["success"]
    assert rpc._connection.timeouts == [Teensy4.RPC_TIMEOUT_S + 50.0, Teensy4.RPC_TIMEOUT_S]


def test_short_read_raises_timeout():
    """[Unhappy] with a timeout, simple_rpc looped forever on a string answer that never ends"""
    connection = serial.serial_for_url("loop://", timeout=0.05)
    teensy_module._raise_on_short_read(connection)
    connection.write(b"ok\0")
    assert simple_rpc_io.read_byte_string(connection) == b"ok"
    connection.write(b"no end")
    with pytest.raises(SerialTimeoutException):
        simple_rpc_io.read_byte_string(connection)
    connection.close()


class FakeInterface:
    """Stands in for simple_rpc Interface, opening fails on port 'bad'"""
    opened = []

    def __init__(self, port, autoconnect=True):
        assert not autoconnect
        self.port = port
        self._connection = FakeConnection()
        self._connection.read = lambda size=1: b""
        self.open_timeout = None
        FakeInterface.opened.append(self)

    def open(self):
        self.open_timeout = self._connection.timeout
        if self.port == "bad":
            raise IOError("could not open device")


def test_open_rpc_sets_read_timeout(monkeypatch):
    monkeypatch.setattr(teensy_module, "Interface", FakeInterface)
    rpc = teensy_module._open_rpc("good", 1.5)
    assert rpc.open_timeout == 1.5
    with pytest.raises(SerialTimeoutException):
        rpc._connection.read(1)


def test_init_open_failure_closes_port(monkeypatch):
    """[Unhappy]"""
    FakeInterface.opened = []
    monkeypatch.setattr(teensy_module, "Interface", FakeInterface)
    t = Teensy4("bad", loggerIn=logging.getLogger("test.teensy4"))
    assert not t.init()
    assert t.rpc is None
    assert FakeInterface.opened[0]._connection.closed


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
    monkeypatch.setattr(teensy_module, "Interface", make_interface)
    return teensy_module._open_rpc("port", timeout_s)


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
    """A Teensy4 running firmware 0.0.1"""

    def call_method(self, name, *args):
        if name == "version":
            self.calls.append((name, args))
            return json.dumps({"success": True, "method": name, "result": {"version": "0.0.1"}})
        return super().call_method(name, *args)


def test_init_records_firmware_mismatch():
    """[Unhappy] the firmware version was only in the log"""
    t = make_teensy(OldFirmwareRPC())
    assert not t.init()
    assert t.fw_mismatch == "0.0.1"
    assert make_teensy().fw_mismatch is None


@pytest.mark.parametrize("rpc_class", [FakeRPC, OldFirmwareRPC])
def test_init_refuses_a_bond(rpc_class):
    """[Unhappy] a BOND on the same computer was reported as a Teensy4 to update, and
    teensy4_Update_0.scr skips it.  With the same version number the BOND was used as a Teensy4,
    the indicator GPIOs are other signals on a BOND"""
    rpc = rpc_class()
    rpc.device["methods"]["bist_voltage"] = {}
    t = make_teensy(rpc)
    assert not t.init()
    assert t.fw_mismatch is None
    assert rpc.calls == []


def test_hwdrv_notice_names_firmware_mismatch(fake_udev, monkeypatch):
    """[Unhappy] a Teensy4 with old firmware only gave 'no Teensy found', or one fewer"""
    notices = []
    monkeypatch.setattr(hwdrv_module, "pub_notice",
                        lambda msg, **k: notices.append((msg, k.get("type"))))
    monkeypatch.setattr(FakeHwdrvTeensy, "fw_mismatch", None, raising=False)
    monkeypatch.setattr(FakeHwdrvTeensy, "my_version", FW_VERSION, raising=False)
    original_init = FakeHwdrvTeensy.init

    def init(self):
        if self.port == "/dev/ttyACM8":
            self.fw_mismatch = "0.0.1"
            return False
        return original_init(self)

    monkeypatch.setattr(FakeHwdrvTeensy, "init", init)
    fake_udev += [FakeUdevDevice("/dev/ttyACM1", "/usb3/3-2.1"),
                  FakeUdevDevice("/dev/ttyACM8", "/usb3/3-2.8"),
                  FakeUdevDevice("/dev/ttyACM9", "/usb3/3-2.9")]
    num, _, _ = hwdrv_module.HWDriver().discover_channels()
    assert num == 1
    fw = [msg for msg, notice_type in notices if notice_type == NOTICE_TYPE.ERROR]
    assert len(fw) == 1
    assert "/dev/ttyACM8" in fw[0] and "0.0.1" in fw[0] and FW_VERSION in fw[0]
    assert "teensy4_Update_0.scr" in fw[0]


class WireConnection:
    """Serial port of a real simple_rpc Interface, records the bytes sent to the Teensy"""
    timeout = None

    def __init__(self):
        self.sent = b""
        self.answer = b'{"success": true, "method": "x", "result": {}}\0'

    def write(self, data):
        self.sent += data

    def read(self, size=1):
        data, self.answer = self.answer[:size], self.answer[size:]
        return data


@pytest.mark.parametrize("pin, sent", [
    (14, b"\x03\x0e\0"),
    # [Unhappy] simple_rpc had already sent the method number, the Teensy then took the first
    # bytes of the next RPC as the argument
    (70000, b""), (None, b""), ("A0", b""), (float("inf"), b""),
])
def test_bad_argument_sends_nothing(pin, sent):
    rpc = Interface("loop://", autoconnect=False)
    rpc._connection = WireConnection()
    rpc.device["methods"]["read_gpio"] = parse_line(3, b"s: h;read_gpio: Read a GPIO")
    t = make_teensy(rpc)
    r = t.read_gpio(pin)
    assert r["success"] is bool(sent)
    assert rpc._connection.sent == sent
    assert t.rpc is rpc  # the port stays open


# ---- firmware update (teensy4_Update_0.scr) ---------------------------------------------------

class FakeUpdateTeensy:
    """Stands in for Teensy4 in the update hwdrv, runs old firmware 0.1.0, connect fails on
    /dev/ttyACM9, a BOND is on /dev/ttyACM4, version fails on /dev/ttyACM5, unique_id on
    /dev/ttyACM6."""
    closed = []

    def __init__(self, port, loggerIn=None):
        self.port = port
        self.port_in_use = port == "/dev/ttyACM8"

    def connect(self):
        return self.port not in ("/dev/ttyACM8", "/dev/ttyACM9")

    def init(self):
        raise AssertionError("the update hwdrv must not call init(), it checks the version")

    def list(self):
        methods = ["version", "unique_id", "reboot_to_bootloader"]
        return methods + ["bist_voltage"] if self.port == "/dev/ttyACM4" else methods

    def version(self):
        return {"success": self.port != "/dev/ttyACM5", "result": {"version": "0.1.0"}}

    def unique_id(self):
        if self.port == "/dev/ttyACM6":
            return {"success": False, "result": {"error": "x"}}
        return {"success": True, "result": {"unique_id": "uid-" + self.port}}

    def close(self):
        FakeUpdateTeensy.closed.append(self.port)


@pytest.fixture
def update_udev(fake_udev, monkeypatch):
    """the udev device list, and the notices the update hwdrv publishes"""
    monkeypatch.setattr(update_module, "Teensy4", FakeUpdateTeensy)
    notices = []
    monkeypatch.setattr(update_module, "pub_notice",
                        lambda msg, **k: notices.append((msg, k.get("type"))))
    FakeUpdateTeensy.closed = []
    return fake_udev, notices


def test_update_hwdrv_accepts_other_firmware_version(update_udev):
    """[Unhappy] teensy4_Update_0.scr used hwdrv_teensy4, which refuses a Teensy4 running another
    firmware version, so an old Teensy4 could never be updated"""
    devices, _ = update_udev
    devices += [FakeUdevDevice("/dev/ttyACM2", "/usb3/3-10"),
                FakeUdevDevice("/dev/ttyACM1", "/usb3/3-2")]
    num, driver_type, drivers = update_module.HWDriver().discover_channels()
    assert num == 2 and driver_type == "TEENSY4_UPDATE"
    assert [(d["id"], d["port"]) for d in drivers] == [(0, "/dev/ttyACM1"), (1, "/dev/ttyACM2")]
    assert drivers[0]["fw_version"] == "0.1.0"
    assert drivers[0]["unique_id"] == "uid-/dev/ttyACM1"
    assert "play" not in drivers[0]
    assert FakeUpdateTeensy.closed == []


def test_update_hwdrv_skips_bond(update_udev):
    """[Edge] a BOND is a Teensy too, it must not get the teensy4 firmware"""
    devices, _ = update_udev
    devices += [FakeUdevDevice("/dev/ttyACM4", "/usb3/3-1"),
                FakeUdevDevice("/dev/ttyACM1", "/usb3/3-2")]
    num, _, drivers = update_module.HWDriver().discover_channels()
    assert num == 1 and drivers[0]["port"] == "/dev/ttyACM1"
    assert FakeUpdateTeensy.closed == ["/dev/ttyACM4"]


@pytest.mark.parametrize("port, notice", [
    ("/dev/ttyACM9", "no Teensy found"), ("/dev/ttyACM5", "no Teensy found"),
    ("/dev/ttyACM6", "no Teensy found"),
    ("/dev/ttyACM8", "no Teensy found, in use by another script or program: /dev/ttyACM8")])
def test_update_hwdrv_failure_closes_port(update_udev, port, notice):
    """[Unhappy]"""
    devices, notices = update_udev
    devices.append(FakeUdevDevice(port, "/usb3/3-2"))
    num, _, drivers = update_module.HWDriver().discover_channels()
    assert num == -1 and drivers == []
    assert FakeUpdateTeensy.closed == [port]
    assert len(notices) == 1 and notices[0][0].endswith(notice)
    assert notices[0][1] == NOTICE_TYPE.ERROR
