#! /usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2026
Martin Guthrie

"""
import os
import logging
from core.const import NOTICE_TYPE
from core.sys_log import pub_notice

from public.prism.drivers.teensy4.Teensy4 import Teensy4
from public.prism.drivers.teensy4.hwdrv_teensy4 import teensy_ports, usb_path_sort_key

DRIVER_TYPE = "TEENSY4_UPDATE"


class HWDriver(object):
    """
    HWDriver is a class that installs a HW driver into the shared state.
    This is not the HW driver itself, just an installer.

    When a script is loaded, there is a config section that lists all the HWDriver
    to call, for example,

      "config": {
        # drivers: list of code to initialize the test environment, must be specified
        "drivers": ["public.prism.drivers.teensy4.hwdrv_teensy4_update"]
      },

    drivers is a list, so multiple HWDriver can be installed.

    This driver is for updating the firmware of Teensy4s that are already programmed.

    This is only used with script: teensy4_Update_0.scr.

    Unlike hwdrv_teensy4, it only connects to each Teensy4 and reads its unique id and
    firmware version.  The firmware version is NOT checked, so a Teensy4 running an older
    (or newer) firmware is found and can be updated.  UPD020_verify checks the new firmware
    with the full driver init.

    A port in use by another script or program is skipped, and so is a BOND (A4401), its
    firmware is updated with bond_update_0.scr.

    !! NOTE: Every other Teensy running a simpleRPC server is updated, whatever its firmware is.
    !!       Unplug a jig controller with other firmware before loading the script.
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

        [ {"id": i,                    # slot number of the channel, USB path order
           "version": <VERSION>,       # version of this hwdrv
           "hwdrv": <object>,          # Teensy4 instance, connected only (see connect())
           "close": <callback>,
           "unique_id": <unique_id>,   # Teensy MAC
           "usb_path": <path>,         # USB device path, finds the port after the update
           "port": <port>,
           "fw_version": <version>,    # firmware version running before the update
          }, ...
        ]

        :return: <#>, <driver_type>, <list>
            where
                #:      >0 number of channels, <0 error
                driver_type: String constant identifying Installed drivers type
                list:   List of installed driver dicts
        """
        sender = "{}.{}".format(self.SFN, __class__.__name__)  # for debug purposes

        ports_in_use = []  # ports open in another script or program, for the notice
        port_candidates = teensy_ports()
        self.logger.info("Serial Ports to look for Teensy {}".format(port_candidates))
        for port, usb_path in port_candidates:
            self.logger.info(f"Trying teensy at {port}")
            hwdrv = Teensy4(port, loggerIn=logging.getLogger("teensy.try"))
            if not hwdrv.connect():
                hwdrv.close()
                if getattr(hwdrv, "port_in_use", False):
                    self.logger.info(f"skipped {port}, it is in use")
                    ports_in_use.append(port)
                    continue
                self.logger.error("failed on {}...".format(port))
                continue

            if "bist_voltage" in hwdrv.list():  # every BOND firmware has it, teensy4_server not
                self.logger.info(f"skipped {port}, it is a BOND")
                hwdrv.close()
                continue

            version = hwdrv.version()
            answer = hwdrv.unique_id()
            if not version['success'] or not answer['success']:
                self.logger.error(f"failed on {port}, version {version}, unique_id {answer}")
                hwdrv.close()
                continue

            _teensy = {"port": port,
                       "version": self.VERSION,
                       "hwdrv": hwdrv,
                       "unique_id": answer['result']['unique_id'],
                       "usb_path": usb_path,
                       "fw_version": version['result']['version'],
                       "close": hwdrv.close}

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
        for idx, t in enumerate(self.teensys):
            t["id"] = idx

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
#     $ python -m public.prism.drivers.teensy4.hwdrv_teensy4_update
#
if __name__ == '__main__':
    logging.basicConfig()
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)

    d = HWDriver()
    d.discover_channels()
    logger.info("Number channels: {}".format(d.num_channels()))
