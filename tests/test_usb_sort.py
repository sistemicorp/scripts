"""Tests for usb_path_sort_key(), a copy in each driver that numbers its channels by USB
path, the channel order of those drivers, and the claims and missing probes of the probe
drivers.

Run from the scripts repo root: python -m pytest tests
No hardware is used, the pyudev scan is replaced with a fake list.
"""
import subprocess
import types

import pyudev
import pytest

from core.const import NOTICE_TYPE
from public.prism.drivers.A4401_BOND import hwdrv_A4401_BOND as bond_hwdrv
from public.prism.drivers.A4401_BOND import hwdrv_A4401_BOND_update as bond_update_hwdrv
from public.prism.drivers.nrfprog import hwdrv_nrfjprog as nrfjprog_hwdrv
from public.prism.drivers.scanners import hwdrv_scanners as scanners_hwdrv
from public.prism.drivers.segger import hwdrv_segger as segger_hwdrv
from public.prism.drivers.stlinkv3mods import hwdrv_stlinkv3mods as stlink_hwdrv
from public.prism.drivers.stlinkv3mods.STLINK import STLINKprog
from public.prism.drivers.teensy4 import hwdrv_teensy4 as teensy4_hwdrv

# every driver has its own copy, the tests run on each, so the copies stay the same
SORT_KEYS = [bond_hwdrv.usb_path_sort_key, nrfjprog_hwdrv.usb_path_sort_key,
             scanners_hwdrv.usb_path_sort_key, segger_hwdrv.usb_path_sort_key,
             stlink_hwdrv.usb_path_sort_key, teensy4_hwdrv.usb_path_sort_key]

ROOT = "/devices/pci0000:00/0000:00:14.0/usb1"
# a string sort puts these in the wrong order: '1-10' < '1-2' and '1-3.10' < '1-3.2'
PORT_2 = ROOT + "/1-2"
PORT_10 = ROOT + "/1-10"


@pytest.fixture(params=SORT_KEYS, ids=lambda f: f.__module__.rsplit(".", 1)[-1])
def by_key(request):
    """ :return: function that sorts paths with one driver's usb_path_sort_key() """
    return lambda paths: sorted(paths, key=request.param)


def test_bond_update_uses_bond_sort_key():
    assert bond_update_hwdrv.usb_path_sort_key is bond_hwdrv.usb_path_sort_key


def test_root_port_10_after_port_2(by_key):
    """[Edge] many host controllers number their root ports up to 10 and more"""
    assert by_key([PORT_10, PORT_2]) == [PORT_2, PORT_10]


def test_hub_port_10_after_port_2(by_key):
    """[Edge] a hub with more than 9 ports"""
    hub_10 = ROOT + "/1-3/1-3.10/1-3.10:1.0/tty/ttyACM0"
    hub_2 = ROOT + "/1-3/1-3.2/1-3.2:1.0/tty/ttyACM1"
    assert by_key([hub_10, hub_2]) == [hub_2, hub_10]


def test_bus_10_after_bus_2(by_key):
    usb10 = "/devices/pci0000:00/0000:00:14.0/usb10/10-1"
    usb2 = "/devices/pci0000:00/0000:00:14.0/usb2/2-1"
    assert by_key([usb10, usb2]) == [usb2, usb10]


def test_same_order_as_string_sort_for_single_digits(by_key):
    paths = [ROOT + "/1-{}/1-{}.{}".format(a, a, b) for a in range(1, 10) for b in range(1, 10)]
    assert by_key(reversed(paths)) == sorted(paths)


@pytest.mark.parametrize("first, second", [
    # Intel, chipset xHCI and an add-in xHCI behind a root port
    ("/devices/pci0000:00/0000:00:14.0/usb3/3-1",
     "/devices/pci0000:00/0000:00:1c.4/0000:05:00.0/usb1/1-1"),
    ("/devices/pci0000:00/0000:00:14.0/usb1/1-1", "/devices/pci0000:00/0000:00:1d.0/usb2/2-1"),
    # AMD, controllers on different PCI buses
    ("/devices/pci0000:00/0000:00:01.2/0000:02:00.0/usb1/1-1",
     "/devices/pci0000:00/0000:00:08.1/0000:0b:00.3/usb3/3-1"),
    ("/devices/pci0000:00/0000:00:08.1/0000:09:00.3/usb3/3-1",
     "/devices/pci0000:00/0000:00:08.1/0000:0a:00.3/usb5/5-1"),
])
def test_host_controllers_keep_string_order(first, second, by_key):
    """[Edge] the PCI address is hex, it compares as text like a plain string sort, so
    devices on different host controllers keep their order"""
    assert sorted([second, first]) == [first, second]
    assert by_key([second, first]) == [first, second]
    # under each controller, port 10 still sorts after port 2
    a10, a2, b10, b2 = first + ".10", first + ".2", second + ".10", second + ".2"
    assert by_key([b10, a10, b2, a2]) == [a2, a10, b2, b10]


def test_none_and_empty_sort_first(by_key):
    """[Edge] None and '' sort first, a path without a USB bus compares as text"""
    a = "/devices/pci0000:00/0000:00:1a.0/usb3/3-1"
    b = "/devices/virtual/tty/ttyS0"
    assert by_key([b, None, a, ""])[:2] in ([None, ""], ["", None])
    assert by_key([b, a]) == sorted([b, a])


# ---- drivers ----------------------------------------------------------------------------------

class FakeDevice:
    def __init__(self, path, node=None, attributes=None, properties=None, parent=None):
        self.device_path = path
        self.device_node = node
        self.attributes = attributes or {}
        self.properties = properties or {}
        self.parent = parent

    def find_parent(self, subsystem, device_type=None):
        return self.parent


@pytest.fixture
def udev(monkeypatch):
    """ every driver reads the fake device list, :return: the list """
    devices = []
    context = types.SimpleNamespace(list_devices=lambda *a, **k: devices)
    monkeypatch.setattr(pyudev, "Context", lambda: context)
    for module in (bond_hwdrv, bond_update_hwdrv, nrfjprog_hwdrv, scanners_hwdrv,
                   segger_hwdrv, stlink_hwdrv, teensy4_hwdrv):
        monkeypatch.setattr(module, "pub_notice", lambda *a, **k: None)
    return devices


class FakeJig:
    """ stands in for the Teensy4 and A4401_BOND drivers """
    JIG_CLOSE_GPIO = None

    def __init__(self, port, loggerIn=None, header_def_filename=None, name=None):
        self.port = port
        self.config = {"name": name}

    def config_summary(self):
        return str(self.config)

    def init(self, *a, **k):
        return True

    def connect(self):
        return True

    def version(self):
        return {"success": True, "result": {"version": "0.0.0"}}

    def bond_config_get(self):
        return {"success": True, "result": {"name": "EXAMPLE"}}

    def unique_id(self):
        return {"success": True, "result": {"unique_id": "uid-" + self.port}}

    def close(self):
        pass

    def jig_closed_detect(self):
        return False

    def show_pass_fail(self, p=False, f=False, o=False):
        pass

    def jig_reset(self):
        pass


def add_teensys(devices):
    """ port 10 is found first, it must still be channel 1 """
    parent = types.SimpleNamespace(attributes={"manufacturer": b"Teensyduino"})
    devices += [FakeDevice(PORT_10 + "/1-10:1.0/tty/ttyACM0", "/dev/ttyACM0", parent=parent),
                FakeDevice(PORT_2 + "/1-2:1.0/tty/ttyACM1", "/dev/ttyACM1", parent=parent)]


def ports(drivers):
    return [(d["id"], d["port"]) for d in drivers]


def test_teensy4_channel_order(udev, monkeypatch):
    monkeypatch.setattr(teensy4_hwdrv, "Teensy4", FakeJig)
    add_teensys(udev)
    num, _, drivers = teensy4_hwdrv.HWDriver().discover_channels()
    assert num == 2
    assert ports(drivers) == [(0, "/dev/ttyACM1"), (1, "/dev/ttyACM0")]


def test_bond_channel_order(udev, monkeypatch):
    monkeypatch.setattr(bond_hwdrv, "A4401_BOND", FakeJig)
    add_teensys(udev)
    num, _, drivers = bond_hwdrv.HWDriver().discover_channels(
        {"hdr_def": "hdr._json", "name": "EXAMPLE"})
    assert num == 2
    assert ports(drivers) == [(0, "/dev/ttyACM1"), (1, "/dev/ttyACM0")]


def test_bond_update_channel_order_matches_bond(udev, monkeypatch):
    """ the update driver must number the BONDs like hwdrv_A4401_BOND """
    monkeypatch.setattr(bond_update_hwdrv, "A4401_BOND", FakeJig)
    add_teensys(udev)
    num, _, drivers = bond_update_hwdrv.HWDriver().discover_channels({"target": "EXAMPLE"})
    assert num == 2
    assert ports(drivers) == [(0, "/dev/ttyACM1"), (1, "/dev/ttyACM0")]


def test_nrfjprog_channel_order(udev, monkeypatch):
    monkeypatch.setattr(nrfjprog_hwdrv, "cli_version", lambda: (True, "nrfjprog 10"))
    udev += [FakeDevice(PORT_10, attributes={"manufacturer": b"SEGGER", "serial": b"000683000010"}),
             FakeDevice(PORT_2, attributes={"manufacturer": b"SEGGER", "serial": b"000683000002"})]
    num, _, drivers = nrfjprog_hwdrv.HWDriver().discover_channels()
    assert num == 2
    assert [(d["id"], d["unique_id"]) for d in drivers] == [(0, "683000002"), (1, "683000010")]


def test_segger_channel_order(udev):
    udev += [FakeDevice(PORT_10, properties={"ID_SERIAL": "SEGGER_J-Link_000683000010"}),
             FakeDevice(PORT_2, properties={"ID_SERIAL": "SEGGER_J-Link_000683000002"})]
    d = segger_hwdrv.HWDriver()
    d.discover_channels()
    assert [(s["id"], s["usb_path"]) for s in d.seggers] == [(0, PORT_2), (1, PORT_10)]


def stlink_attributes(serial):
    return {"manufacturer": b"STMicroelectronics", "product": b"STLINK-V3", "serial": serial}


def test_stlink_channel_order_and_serial(udev, monkeypatch):
    """ [Unhappy] leading zeros were stripped from the probe serial, which is hex, and
    STM32_Programmer_CLI did not find the probe """
    monkeypatch.setattr(stlink_hwdrv, "cli_version", lambda: (True, "2.22.0"))
    monkeypatch.setattr(STLINKprog, "version",
                        lambda self: subprocess.CompletedProcess([], 0, "", ""))
    udev += [FakeDevice(PORT_10, attributes=stlink_attributes(b"003600383234511733353533")),
             FakeDevice(PORT_2, attributes=stlink_attributes(b"0029001F3234510B33353533\n"))]
    num, _, drivers = stlink_hwdrv.HWDriver().discover_channels()
    assert num == 2
    assert [(d["id"], d["unique_id"]) for d in drivers] == [
        (0, "0029001F3234510B33353533"), (1, "003600383234511733353533")]
    assert drivers[1]["hwdrv"].serial_num == "003600383234511733353533"


def test_scanners_order(udev):
    udev += [FakeDevice(PORT_10, attributes={"manufacturer": b"Datalogic"}),
             FakeDevice(PORT_2, attributes={"manufacturer": b"Datalogic"})]
    assert scanners_hwdrv.HWDriver().find_scanners() == [PORT_2, PORT_10]


# ---- probe claims -----------------------------------------------------------------------------
# Prism refuses a claim held by another loaded script, see a08-prismNG
# tests/core/functional/test_runners_share_station.py.  These check the claims it gets.

def discover_stlinks(udev, monkeypatch, serials):
    monkeypatch.setattr(stlink_hwdrv, "cli_version", lambda: (True, "2.22.0"))
    monkeypatch.setattr(STLINKprog, "version",
                        lambda self: subprocess.CompletedProcess([], 0, "", ""))
    udev[:] = [FakeDevice(p, attributes=stlink_attributes(sn)) for p, sn in serials]
    return stlink_hwdrv.HWDriver().discover_channels()[2]


def discover_jlinks(udev, monkeypatch, serials):
    monkeypatch.setattr(nrfjprog_hwdrv, "cli_version", lambda: (True, "nrfjprog 10"))
    udev[:] = [FakeDevice(p, attributes={"manufacturer": b"SEGGER", "serial": sn})
               for p, sn in serials]
    return nrfjprog_hwdrv.HWDriver().discover_channels()[2]


PROBE_SERIALS = [(PORT_2, b"000683000002"), (PORT_10, b"000683000010")]


@pytest.mark.parametrize("discover, claims", [
    (discover_stlinks, ["stlink:000683000002", "stlink:000683000010"]),
    (discover_jlinks, ["jlink:683000002", "jlink:683000010"]),
], ids=["stlinkv3mods", "nrfjprog"])
def test_probe_claims(udev, monkeypatch, discover, claims):
    """ each probe is claimed by its serial number, as the CLI tool selects it """
    drivers = discover(udev, monkeypatch, PROBE_SERIALS)
    assert [d["claim"] for d in drivers] == claims


@pytest.mark.parametrize("discover", [discover_stlinks, discover_jlinks],
                         ids=["stlinkv3mods", "nrfjprog"])
def test_second_script_gets_the_same_claim(udev, monkeypatch, discover):
    """ [Unhappy] a second script finds the probe a running script uses: the claim is the same,
    so Prism refuses it, where a USB path could change when the probe is plugged in again """
    first = discover(udev, monkeypatch, [(PORT_2, b"000683000002")])
    second = discover(udev, monkeypatch, [(PORT_10, b"000683000002")])
    assert first[0]["claim"] == second[0]["claim"]


# ---- missing probes ---------------------------------------------------------------------------

def catch_notices(monkeypatch, module):
    """ :return: list of (text, type) of the notices the driver publishes """
    sent = []
    monkeypatch.setattr(module, "pub_notice",
                        lambda msg, sender=None, type=NOTICE_TYPE.NORMAL: sent.append((msg, type)))
    return sent


@pytest.mark.parametrize("module, probe", [(stlink_hwdrv, "STLINK-V3"), (nrfjprog_hwdrv, "J-Link")],
                         ids=["stlinkv3mods", "nrfjprog"])
def test_no_probe_is_error(udev, monkeypatch, module, probe):
    """ [Unhappy] it returned 0 channels, which means shared, with a normal "Found 0!" notice """
    monkeypatch.setattr(module, "cli_version", lambda: (True, "1.0"))
    sent = catch_notices(monkeypatch, module)
    num, _, drivers = module.HWDriver().discover_channels()
    assert (num, drivers) == (-1, [])
    assert "no {} probe found".format(probe) in sent[-1][0]
    assert sent[-1][1] == NOTICE_TYPE.ERROR


def test_stlink_version_check_fails_is_error(udev, monkeypatch):
    """ [Unhappy] the probe was skipped, channel 0 then used the probe of channel 1 """
    monkeypatch.setattr(stlink_hwdrv, "cli_version", lambda: (True, "2.22.0"))
    monkeypatch.setattr(STLINKprog, "version", lambda self: subprocess.CompletedProcess(
        [], 124 if self.serial_num == "BAD" else 0, "", ""))
    sent = catch_notices(monkeypatch, stlink_hwdrv)
    udev += [FakeDevice(PORT_10, attributes=stlink_attributes(b"GOOD")),
             FakeDevice(PORT_2, attributes=stlink_attributes(b"BAD"))]
    num, _, drivers = stlink_hwdrv.HWDriver().discover_channels()
    assert (num, drivers) == (-1, [])
    assert "BAD version check failed" in sent[-1][0]
    assert sent[-1][1] == NOTICE_TYPE.ERROR
