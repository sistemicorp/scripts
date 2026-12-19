#! /usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2023-2025
Martin Guthrie

"""
import os
import logging
from core.const import NOTICE_TYPE
from core.sys_log import pub_notice

from public.prism.drivers.A4401_BOND.A4401_BOND import A4401_BOND, DRIVER_TYPE_PROG

# bound here, the tests stand in for A4401_BOND
NAME_MAX = A4401_BOND.NAME_MAX
name_settable = A4401_BOND.name_settable
NAME_ALL = A4401_BOND.NAME_ALL
DRIVER_TYPE = DRIVER_TYPE_PROG


class HWDriver(object):
    """
    HWDriver is a class that installs a HW driver into the shared state.
    This is not the HW driver itself, just an installer.

    When a script is loaded, there is a config section that lists all the HWDriver
    to call, for example,

      "config": {
        # drivers: list of code to initialize the test environment, must be specified
        "drivers": [["public.prism.drivers.A4401_BOND.hwdrv_A4401_BOND_prog",
                     {"name": "<BOND name>"}]]
      },

    drivers is a list, so multiple HWDriver can be installed.

    This driver is for programming the Teensy4 on an attached BOND (A4401).  It does not
    scan USB, it always reports one channel, and the script programs the Teensy4 with
    the teensy CLI programming utility.

    This is only used with script: bond_progfresh_0.scr.

    name is the BOND name PROG040_config writes with the board config, the name the scripts
    using this BOND give hwdrv_A4401_BOND, see A4401_BOND.bond_config_set().

    !! NOTE: Only one Teensy should be connected, multiple Teensys are not supported !!
    !!       The teensy CLI programming utility cannot program a specific USB connected Teensy,
    !!       it will scan USB, looking for any Teensy.

    """
    SFN = os.path.basename(__file__)
    VERSION = "0.0.1"

    def __init__(self):
        self.logger = logging.getLogger("{}".format(self.SFN))
        self.logger.info("Start")
        self._num_chan = 0
        self.teensys = []

    def discover_channels(self, scriptArgs=None):
        """ Determine the number of channels, and populate hw drivers into shared state

        :param scriptArgs: {"name": <BOND name to write>}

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

        name = scriptArgs.get("name") if isinstance(scriptArgs, dict) else None
        if not isinstance(scriptArgs, dict) or set(scriptArgs) != {"name"} or \
                not name_settable(name):
            msg = (f"HWDriver:{self.SFN}: driver arguments must be {{\"name\": <BOND name>}}, "
                   f"1 to {NAME_MAX} characters A-Z a-z 0-9 _ - ., not {NAME_ALL}, "
                   f"got {scriptArgs!r}")
            self.logger.error(msg)
            pub_notice(msg, sender=sender, type=NOTICE_TYPE.ERROR)
            return -1, DRIVER_TYPE, []

        # Fake - always report that one Teensy was found.
        # FIXME: could spawn out to `lsusb` to make sure one is there?
        _teensy = {}
        _teensy['id'] = 0
        _teensy['version'] = "0.0"
        _teensy['unique_id'] = "0.0"
        _teensy['name'] = name
        self.teensys.append(_teensy)

        self._num_chan = len(self.teensys)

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
#     $ python -m public.prism.drivers.A4401_BOND.hwdrv_A4401_BOND_prog
#   or from PyCharm (be sure to set the working directory as ~/git/scripts, else imports will fail)
# - the purpose is to validate discover_channels() is working
# - ~/git/scripts/core has stand-ins for the Prism core imports, pub_notice() only logs
#
if __name__ == '__main__':
    logging.basicConfig()
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)

    d = HWDriver()
    d.discover_channels({"name": A4401_BOND.NAME_DEFAULT})
    logger.info("Number channels: {}".format(d.num_channels()))
