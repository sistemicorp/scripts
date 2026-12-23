#! /usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2021-2026
Owen Li, Martin Guthrie

"""
import os
import logging
import re
import pyudev
from core.const import NOTICE_TYPE
from core.sys_log import pub_notice

from public.prism.drivers.A4401_BOND.A4401_BOND import A4401_BOND, DRIVER_TYPE

# bound here, the tests stand in for A4401_BOND
NAME_MAX = A4401_BOND.NAME_MAX
name_valid = A4401_BOND.name_valid
NAME_ALL = A4401_BOND.NAME_ALL


# Channel order by USB path, kept in this driver so the driver folder stands alone.
# A plain string sort puts port 10 before port 2 ('1-10' < '1-2', '1-3.10' < '1-3.2').  The text
# up to the USB bus ('.../usb1') compares as text, so devices on different host controllers keep
# the order of a string sort, the rest compares its numbers as numbers.
_USB_BUS = re.compile(r"/usb(\d+)(/|$)")
_USB_NUMBERS = re.compile(r"(\d+)")


def usb_path_sort_key(path):
    """ Sort key for a USB device path (pyudev device.device_path), port 2 before port 10

    :param path: <str> for example /devices/pci0000:00/0000:00:14.0/usb1/1-3/1-3.2/..., None or ''
                 sorts first
    :return: key, (text up to the USB bus number, [text, number, text, ...])
    """
    path = path or ""
    m = _USB_BUS.search(path)
    if not m:
        return path, []
    split = m.start(1)
    parts = _USB_NUMBERS.split(path[split:])
    return path[:split], [int(p) if i % 2 else p for i, p in enumerate(parts)]


# Information:
# USB devices are found with pyudev, see https://pyudev.readthedocs.io
# - device.properties are the udev properties, USB Property Keys:
#   DEVLINKS, DEVNAME, DEVPATH, ID_BUS, ID_MODEL, ID_MODEL_ENC, ID_MODEL_FROM_DATABASE, ID_MODEL_ID
#   ID_PATH, ID_PATH_TAG, ID_REVISION, ID_SERIAL, ID_SERIAL_SHORT, ID_TYPE,
#   ID_USB_CLASS_FROM_DATABASE, ID_USB_DRIVER, ID_USB_INTERFACES, ID_USB_INTERFACE_NUM, ID_VENDOR,
#   ID_VENDOR_ENC, ID_VENDOR_FROM_DATABASE, ID_VENDOR_ID, MAJOR, MINOR, SUBSYSTEM, TAGS,
#   USEC_INITIALIZED
# - device.attributes are the sysfs attributes (bytes), useful ones are
#   manufacturer, product, serial, idVendor, idProduct
# - to see everything a device has, from a terminal,
#     $ udevadm info -q property -n /dev/ttyACM0   (properties)
#     $ udevadm info -a -n /dev/ttyACM0            (attributes, of the device and its parents)
#   or in code,
#     for a in device.attributes.available_attributes:
#         print(a, device.attributes.get(a))
# - USB permissions: Prism in Docker runs as root, a user account (like when developing)
#   needs a udev rule, see ~/git/scripts/udev-install-usbusers.sh
# - more than one device is put in channel order by its USB path, which is set by the
#   USB hub port, so a jig keeps its channel number as long as it stays on the same port

TEENSY_MANUFACTURER = "Teensyduino"


def teensy_ports():
    """ Teensy serial ports
    - only ttyACM devices whose USB manufacturer is Teensyduino, other serial devices
      (STLINK, J-Link, ...) must never be opened, the simpleRPC handshake sends them a byte,
      and waits RPC_TIMEOUT_S for an answer

    :return: [(<device node>, <USB device path>), ...], the USB path sets the slot order
    """
    ports = []
    for device in pyudev.Context().list_devices(subsystem='tty'):
        if not device.device_node or 'ttyACM' not in device.device_node:
            continue
        usb_device = device.find_parent('usb', 'usb_device')
        if usb_device is None:
            continue
        manufacturer = usb_device.attributes.get('manufacturer')
        if manufacturer and manufacturer.decode('utf-8') == TEENSY_MANUFACTURER:
            ports.append((device.device_node, device.device_path))
    return ports


class HWDriver(object):
    """
    HWDriver is a class that installs a HW driver into the shared state.
    This is not the HW driver itself, just an installer.

    When a script is loaded, there is a config section that lists all the HWDriver
    to call, for example,

      "config": {
        # drivers: list of code to initialize the test environment, must be specified
        "drivers": [["public.prism.drivers.A4401_BOND.hwdrv_A4401_BOND",
                     {"hdr_def": "<path to pogo_hdr_definition._json>",
                      "name": "<BOND name>"}]]
      },

    drivers is a list, so multiple HWDriver can be installed.

    Finds attached BONDs (A4401, Teensy4 based) running the Prism simpleRPC server
    (see teensy_ports()) whose name is "name", one channel per BOND, in USB path order.
    BONDs with another name are left alone, they can belong to another station or another
    kind of jig on the same computer.  A BOND that fails init() or unique_id() is skipped.
    The BOND name is set with bond_progfresh_0.scr or bond_config_0.scr, see
    A4401_BOND.bond_config_set().  A port in use by another script or program is skipped, and
    so is a Teensy that is not a BOND, such as a teensy4 jig controller.
    The name BOND_ALL (A4401_BOND.NAME_ALL) uses every BOND, whatever its name, for example to
    self test all the attached BONDs.
    """
    SFN = os.path.basename(__file__)
    VERSION = "0.0.1"

    def __init__(self):
        self.logger = logging.getLogger("{}".format(self.SFN))
        self.logger.info("Start")
        self._num_chan = 0
        self.teensys = []  # holds a list of all objects found

    def discover_channels(self, scriptArgs=None):
        """ Determine the number of channels, and populate hw drivers into shared state

        :param scriptArgs: {"hdr_def": <path to the pogo header pin definition file>,
                            "name": <BOND name, only BONDs with this name are used,
                                     BOND_ALL every BOND>}

        [ {"id": i,                    # ~slot number of the channel (see Note 1)
           "version": <VERSION>,       # version of the driver
           "hwdrv": <object>,          # instance of your hardware driver

           # optional
           "close": None,              # register a callback on closing the channel, or None
           "play": jig_closed_detect   # function for detecting jig closed, returns True|False
           "play_poll_sec": 1          # seconds between play calls, 0.2 to 2, default 1
           "show_pass_fail": jig_led   # function for indicating pass/fail (like LED)
           "show_msg": jig_display     # function for indicating test status (like display)
           "jig_reset": jig_reset      # function to reset the jig when the channel is DONE/READY

           # not part of the required block
           "unique_id": <unique_id>,   # unique id of the hardware (for tracking purposes)
           "name": <name>,             # the BOND name, scriptArgs name
           "config": <dict>,           # the BOND board config, see A4401_BOND.bond_config_get()
           ...                         # you may add your own key/values
          }, ...
        ]

        Note:
        1) The hw driver objects are expected to have an 'id' field, the lowest
           id is assigned to channel 0, the next highest to channel 1, etc.
           A shared driver (returns 0 channels) is not assigned a channel, all channels use it.

        :return: <#>, <driver_type>, <list> (use Zero for a device shared across all channels)
            where
                #:      >0 number of channels,
                        0 does not indicate num channels, like a shared hardware driver
                        <0 error
                driver_type: String constant identifying Installed drivers type
                list:   List of installed driver dicts
        """
        sender = "{}.{}".format(self.SFN, __class__.__name__)  # for debug purposes

        args_error = self._args_error(scriptArgs)
        if args_error:
            self.logger.error(args_error)
            pub_notice(f"HWDriver:{self.SFN}: {args_error}", sender=sender,
                       type=NOTICE_TYPE.ERROR)
            return -1, DRIVER_TYPE, []
        hdr_def, name = scriptArgs["hdr_def"], scriptArgs["name"]

        other_names = []  # BONDs found with another name, for the notice when none match
        ports_in_use = []  # ports open in another script or program, for the notice
        port_candidates = teensy_ports()
        self.logger.info("Serial Ports to look for Teensy {}".format(port_candidates))
        for port, usb_path in port_candidates:
            self.logger.info(f"Trying teensy at {port}, name {name}, header pin definition "
                             f"{hdr_def}")
            hwdrv = A4401_BOND(port,
                               loggerIn=logging.getLogger("teensy.try"),
                               header_def_filename=hdr_def,
                               name=name)
            if not hwdrv.init():
                hwdrv.close()
                if getattr(hwdrv, "port_in_use", False):
                    self.logger.info(f"skipped {port}, it is in use")
                    ports_in_use.append(port)
                    continue
                if getattr(hwdrv, "name_mismatch", None):
                    self.logger.info(f"skipped BOND {port}, looking for {name}, "
                                     f"{hwdrv.config_summary()}")
                    other_names.append(hwdrv.name_mismatch)
                    continue
                self.logger.error("failed on {}...".format(port))
                if getattr(hwdrv, "fw_mismatch", None):
                    # without this the operator only sees 'no BOND found', or one BOND fewer
                    pub_notice(f"HWDriver:{self.SFN}: BOND {port} runs firmware "
                               f"{hwdrv.fw_mismatch}, the driver needs {hwdrv.my_version}, "
                               "update it with bond_update_0.scr",
                               sender=sender, type=NOTICE_TYPE.ERROR)
                elif getattr(hwdrv, "init_error", None):
                    pub_notice(f"HWDriver:{self.SFN}: BOND {port} failed: {hwdrv.init_error}",
                               sender=sender, type=NOTICE_TYPE.ERROR)
                continue

            answer = hwdrv.unique_id()
            if not answer['success']:
                self.logger.error("failed on {}...".format('unique_id'))
                hwdrv.close()
                continue

            play = hwdrv.jig_closed_detect if hwdrv.JIG_CLOSE_GPIO is not None else None
            _teensy = {"port": port,
                       "version": self.VERSION,
                       "hwdrv": hwdrv,
                       "unique_id": answer['result']['unique_id'],
                       "name": name,
                       "config": hwdrv.config,  # board config, see A4401_BOND.bond_config_get()
                       "usb_path": usb_path,
                       "close": hwdrv.close,
                       # NOTE: !! If not using jig_closed_detect this should be None !!
                       "play": play,
                       "show_pass_fail": hwdrv.show_pass_fail,
                       "jig_reset": hwdrv.jig_reset}

            self.logger.info(_teensy)
            self.logger.info(f"found BOND {port} {_teensy['unique_id']}, "
                             f"{hwdrv.config_summary()}")
            self.teensys.append(_teensy)

        self._num_chan = len(self.teensys)
        if self._num_chan == 0:
            msg = f"HWDriver:{self.SFN}: no BOND named {name} found"
            if other_names:
                msg += f", found BONDs named {', '.join(sorted(set(other_names)))}"
            if ports_in_use:
                msg += f", in use by another script or program: {', '.join(ports_in_use)}"
            pub_notice(msg, sender=sender, type=NOTICE_TYPE.ERROR)
            return -1, DRIVER_TYPE, []

        # sort based on USB path, slot 0, 1, 2, etc
        self.teensys = sorted(self.teensys, key=lambda d: usb_path_sort_key(d['usb_path']))
        # fix the slot IDs as the slot order is set by the USB path
        for idx, t in enumerate(self.teensys):
            t["id"] = idx

        self.logger.info(self.teensys)

        named = "(any name)" if name == NAME_ALL else f"named {name}"
        pub_notice(f"HWDriver:{self.SFN}: Found {self._num_chan} BOND {named}!", sender=sender)
        self.logger.info("Done: {} channels".format(self._num_chan))
        return self._num_chan, DRIVER_TYPE, self.teensys

    @staticmethod
    def _args_error(scriptArgs):
        """ Check the script driver arguments, see discover_channels()

        :return: None when they are good, else the error message
        """
        usage = '{"hdr_def": <header definition file>, "name": <BOND name>}'
        if not isinstance(scriptArgs, dict):
            return f"driver arguments must be {usage}, got {scriptArgs!r}"
        unknown = set(scriptArgs) - {"hdr_def", "name"}
        if unknown:
            return f"unknown driver arguments {sorted(unknown)}, expected {usage}"
        if not isinstance(scriptArgs.get("hdr_def"), str) or not scriptArgs["hdr_def"]:
            return f"driver argument hdr_def is missing, expected {usage}"
        if not name_valid(scriptArgs.get("name")):
            return (f"driver argument name {scriptArgs.get('name')!r} is missing or invalid, "
                    f"1 to {NAME_MAX} characters A-Z a-z 0-9 _ - .")
        return None

    def num_channels(self):
        return self._num_chan

    def close(self):
        self.logger.info("closed")


# ===============================================================================================
# Debugging code
# - Test your hardware discovery here by running this file from a terminal,
#     $ cd ~/git/scripts
#     $ python -m public.prism.drivers.A4401_BOND.hwdrv_A4401_BOND
#   or from PyCharm (be sure to set the working directory as ~/git/scripts, else imports will fail)
# - the purpose is to validate discover_channels() is working
# - ~/git/scripts/core has stand-ins for the Prism core imports, pub_notice() only logs
#
if __name__ == '__main__':
    logging.basicConfig()
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)

    d = HWDriver()
    d.discover_channels({"hdr_def": "public/prism/drivers/A4401_BOND/pogo_hdr_definition._json",
                         "name": A4401_BOND.NAME_DEFAULT})
    logger.info("Number channels: {}".format(d.num_channels()))
