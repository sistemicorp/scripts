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

from public.prism.drivers.A4401_BOND.A4401_BOND import A4401_BOND, DRIVER_TYPE_UPDATE
from public.prism.drivers.A4401_BOND.hwdrv_A4401_BOND import teensy_ports, usb_path_sort_key

# bound here, the tests stand in for A4401_BOND
NAME_MAX = A4401_BOND.NAME_MAX
NAME_DEFAULT = A4401_BOND.NAME_DEFAULT
name_valid = A4401_BOND.name_valid
name_settable = A4401_BOND.name_settable
NAME_ALL = A4401_BOND.NAME_ALL

DRIVER_TYPE = DRIVER_TYPE_UPDATE


class HWDriver(object):
    """
    HWDriver is a class that installs a HW driver into the shared state.
    This is not the HW driver itself, just an installer.

    When a script is loaded, there is a config section that lists all the HWDriver
    to call, for example,

      "config": {
        # drivers: list of code to initialize the test environment, must be specified
        "drivers": [["public.prism.drivers.A4401_BOND.hwdrv_A4401_BOND_update",
                     {"target": "%%BondName"}]]
      },

    target: only BONDs with this name are used (bond_update_0.scr, the operator types it in
    the BondName script substitution), BOND_ALL (A4401_BOND.NAME_ALL) updates every BOND.
    A firmware before 0.4.0 has no name, it counts as A4401_BOND.NAME_DEFAULT (EXAMPLE), the
    name it has after the update.

    or, to write the board config (bond_config_0.scr), with the BOND name to write, BONDs are
    found whatever their name is,

        "drivers": [["public.prism.drivers.A4401_BOND.hwdrv_A4401_BOND_update",
                     {"name": "<BOND name>"}]]

    drivers is a list, so multiple HWDriver can be installed.

    This driver is for updating the firmware, or the board config, of BONDs that are already
    programmed, used with scripts: bond_update_0.scr, bond_config_0.scr.

    Unlike hwdrv_A4401_BOND, it only connects to each BOND and reads its unique id and
    firmware version.  The firmware version is NOT checked, so a BOND running an older
    (or newer) firmware is found and can be updated.  No header definition file is
    used, the jig does not need to be closed, and the BOND self test is not run.
    A port in use by another script or program is skipped, and so is a Teensy that is not a
    BOND, such as a teensy4 jig controller, it must not get the BOND firmware.
    UPD020_verify checks the new firmware with the full driver init.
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

        :param scriptArgs: {"target": <BOND name>}, only BONDs with this name are used
                           (BOND_ALL: every BOND), or
                           {"name": <BOND name>}, the name PROG040_config writes
                           (bond_config_0.scr), BONDs are found whatever their name is

        [ {"id": i,                    # slot number of the channel, USB path order
           "version": <VERSION>,       # version of this hwdrv
           "hwdrv": <object>,          # A4401_BOND instance, connected only (see connect())
           "close": <callback>,
           "unique_id": <unique_id>,   # Teensy MAC
           "usb_path": <path>,         # USB device path, finds the port after the update
           "port": <port>,
           "fw_version": <version>,    # firmware version running before the update
           "name": <name>,             # scriptArgs name, None without it
           "bond_name": <name>,        # the name of this BOND (NAME_DEFAULT before 0.4.0)
           "config": <dict>,           # its board config, {} without bond_config_get
          }, ...
        ]

        :return: <#>, <driver_type>, <list>
            where
                #:      >0 number of channels, <0 error
                driver_type: String constant identifying Installed drivers type
                list:   List of installed driver dicts
        """
        sender = "{}.{}".format(self.SFN, __class__.__name__)  # for debug purposes

        if not isinstance(scriptArgs, dict) or len(scriptArgs) != 1 or \
                not set(scriptArgs) <= {"name", "target"} or \
                not name_valid(scriptArgs.get("target", "")) and \
                not name_settable(scriptArgs.get("name", "")):
            msg = (f"HWDriver:{self.SFN}: driver arguments must be {{\"target\": <BOND name>}} "
                   f"or {{\"name\": <BOND name>}}, 1 to {NAME_MAX} characters "
                   f"A-Z a-z 0-9 _ - . (name not {NAME_ALL}), got {scriptArgs!r}")
            self.logger.error(msg)
            pub_notice(msg, sender=sender, type=NOTICE_TYPE.ERROR)
            return -1, DRIVER_TYPE, []
        name = scriptArgs.get("name")
        target = scriptArgs.get("target")
        other_names = []  # BONDs found with another name than target
        ports_in_use = []  # ports open in another script or program, for the notice

        port_candidates = teensy_ports()
        self.logger.info("Serial Ports to look for Teensy {}".format(port_candidates))
        for port, usb_path in port_candidates:
            self.logger.info(f"Trying teensy at {port}")
            hwdrv = A4401_BOND(port, loggerIn=logging.getLogger("teensy.try"))
            if not hwdrv.connect():
                hwdrv.close()
                if getattr(hwdrv, "port_in_use", False):
                    self.logger.info(f"skipped {port}, it is in use")
                    ports_in_use.append(port)
                    continue
                self.logger.error("failed on {}...".format(port))
                continue

            version = hwdrv.version()
            answer = hwdrv.unique_id()
            if not version['success'] or not answer['success']:
                self.logger.error(f"failed on {port}, version {version}, unique_id {answer}")
                hwdrv.close()
                continue

            config = self._config(hwdrv)
            if not self._is_bond(hwdrv, config):
                self.logger.info(f"skipped {port}, it is not a BOND")
                hwdrv.close()
                continue

            bond_name = config.get('name') or NAME_DEFAULT
            if target not in (None, NAME_ALL) and bond_name != target:
                self.logger.info(f"skipped BOND {port}, target {target}, "
                                 f"firmware {version['result']['version']}, config {config}")
                other_names.append(bond_name)
                hwdrv.close()
                continue

            _teensy = {"port": port,
                       "version": self.VERSION,
                       "hwdrv": hwdrv,
                       "unique_id": answer['result']['unique_id'],
                       "usb_path": usb_path,
                       "fw_version": version['result']['version'],
                       "name": name,
                       "bond_name": bond_name,
                       "config": config,
                       "close": hwdrv.close}

            self.logger.info(_teensy)
            self.logger.info(f"found BOND {port} {_teensy['unique_id']}, firmware "
                             f"{_teensy['fw_version']}, name {bond_name}, config {config}")
            self.teensys.append(_teensy)

        self._num_chan = len(self.teensys)
        if self._num_chan == 0:
            msg = f"HWDriver:{self.SFN}: no BOND found"
            if target is not None:
                msg = f"HWDriver:{self.SFN}: no BOND named {target} found"
                if other_names:
                    msg += f", found BONDs named {', '.join(sorted(set(other_names)))}"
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

    @staticmethod
    def _config(hwdrv):
        """ The board config of a BOND, {} for a firmware without bond_config_get
        - firmware before 0.4.0 has no name, the caller uses NAME_DEFAULT, the name it has
          after the update
        """
        answer = hwdrv.bond_config_get()
        if answer.get('success'):
            return answer['result']
        return {}

    @staticmethod
    def _is_bond(hwdrv, config):
        """ True for a BOND, other Teensy firmware (teensy4_server) also has version, unique_id
        and reboot_to_bootloader
        - only BOND firmware has bond_config_get, and every BOND firmware has bist_voltage
        """
        if config:
            return True
        # rpc is None when bond_config_get got no answer, see A4401_BOND._call()
        return hwdrv.rpc is not None and "bist_voltage" in hwdrv.list()

    def num_channels(self):
        return self._num_chan

    def close(self):
        self.logger.info("closed")


# ===============================================================================================
# Debugging code
# - Test your hardware discovery here by running this file from a terminal,
#     $ cd ~/git/scripts
#     $ python -m public.prism.drivers.A4401_BOND.hwdrv_A4401_BOND_update
#
if __name__ == '__main__':
    logging.basicConfig()
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)

    d = HWDriver()
    d.discover_channels({"target": NAME_DEFAULT})
    logger.info("Number channels: {}".format(d.num_channels()))
