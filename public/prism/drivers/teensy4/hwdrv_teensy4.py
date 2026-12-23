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

from public.prism.drivers.teensy4.Teensy4 import Teensy4, DRIVER_TYPE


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
        "drivers": ["public.prism.drivers.teensy4.hwdrv_teensy4"]
      },

    drivers is a list, so multiple HWDriver can be installed.

    Finds attached Teensy4s running the Prism simpleRPC server (see teensy_ports()),
    one channel per Teensy4, in USB path order.  A Teensy4 that fails init() or
    unique_id() is skipped, and so is a port in use by another script or program, and a
    BOND (A4401).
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

        :param scriptArgs: not used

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

        ports_in_use = []  # ports open in another script or program, for the notice
        port_candidates = teensy_ports()
        self.logger.info("Serial Ports to look for Teensy {}".format(port_candidates))

        for port, usb_path in port_candidates:
            self.logger.info("Trying teensy at {}...".format(port))
            hwdrv = Teensy4(port, loggerIn=logging.getLogger("teensy.try"))
            if not hwdrv.init():
                hwdrv.close()
                if getattr(hwdrv, "port_in_use", False):
                    self.logger.info(f"skipped {port}, it is in use")
                    ports_in_use.append(port)
                    continue
                self.logger.error("failed on {}...".format(port))
                if getattr(hwdrv, "fw_mismatch", None):
                    # without this the operator only sees 'no Teensy found', or one Teensy fewer
                    pub_notice(f"HWDriver:{self.SFN}: Teensy4 {port} runs firmware "
                               f"{hwdrv.fw_mismatch}, the driver needs {hwdrv.my_version}, "
                               "update it with teensy4_Update_0.scr",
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
                       "usb_path": usb_path,
                       "close": hwdrv.close,
                       # NOTE: !! If not using jig_closed_detect this should be None !!
                       "play": play,
                       "show_pass_fail": hwdrv.show_pass_fail,
                       "jig_reset": hwdrv.jig_reset}

            self.logger.info(_teensy)
            self.teensys.append(_teensy)

        self._num_chan = len(self.teensys)
        if self._num_chan == 0:
            msg = f"HWDriver:{self.SFN}: no Teensy found"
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

        pub_notice("HWDriver:{}: Found {}!".format(self.SFN, self._num_chan), sender=sender)
        self.logger.info("Done: {} channels".format(self._num_chan))
        return self._num_chan, DRIVER_TYPE, self.teensys

    def num_channels(self):
        return self._num_chan

    def close(self):
        self.logger.info("closed")


# ===============================================================================================
# Debugging code
# - Test your hardware discovery here by running this file from a terminal,
#     $ cd ~/git/scripts
#     $ python -m public.prism.drivers.teensy4.hwdrv_teensy4
#   or from PyCharm (be sure to set the working directory as ~/git/scripts, else imports will fail)
# - the purpose is to validate discover_channels() is working
# - ~/git/scripts/core has stand-ins for the Prism core imports, pub_notice() only logs
#
if __name__ == '__main__':
    logging.basicConfig()
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)

    d = HWDriver()
    d.discover_channels()
    logger.info("Number channels: {}".format(d.num_channels()))
