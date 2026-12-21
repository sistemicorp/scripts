#! /usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2026
Martin Guthrie

"""
import os
import re
import logging
from core.sys_log import pub_notice

# import your hardware driver class, and details
from public.prism.drivers.rest.Rest import Rest, VERSION, DRIVER_TYPE

NUM_CHANNELS_DEFAULT = 1
NUM_CHANNELS_MAX = 8
NAME_RE = r"[A-Za-z0-9_-]{1,32}"
PLAY_POLL_SEC = 0.2


class HWDriver(object):
    """
    HWDriver is a class that installs a HW driver into the shared state.
    This is not the HW driver itself, just an installer.

    When a script is loaded, there is a config section that lists all the HWDriver
    to call, for example,

      "config": {
        # drivers: list of code to initialize the test environment, must be specified
        "drivers": [["public.prism.drivers.rest.hwdrv_rest", {"name": "JIG1", "channels": 1}]]
      },

    drivers is a list, so multiple HWDriver can be installed.

    Installs one Rest per channel.  There is no hardware, programs on this computer or the LAN
    start the script and exchange JSON with it, through Prism's REST API.  See README.md.
    """
    SFN = os.path.basename(__file__)  # for logging path

    def __init__(self):
        self.logger = logging.getLogger("{}".format(self.SFN))
        self.logger.info("Start")
        self._num_chan = 0

    def discover_channels(self, scriptArgs=None):
        """ Determine the number of channels, and populate hw drivers into shared state

        :param scriptArgs: {"name": <str>, "channels": <#>}
            name = required, the target name clients use, 1 to 32 letters, digits, "_" or "-"
            channels = 1 to 8, default 1, the same as the script's other drivers

        A bad argument raises ValueError, and the script does not load.

        See hwdrv_fake.py for the fields of a driver item.  This driver also has,
            "claim"     two loaded scripts can't have the same name
            "rest"      object Prism's REST API uses to reach the channel

        :return: <#>, <driver_type>, <list>
        """
        args = scriptArgs or {}
        name = args.get("name")
        channels = args.get("channels", NUM_CHANNELS_DEFAULT)
        unknown = sorted(set(args) - {"name", "channels"})
        if unknown:
            raise ValueError("rest driver: unknown argument: {}".format(", ".join(unknown)))
        if not isinstance(name, str) or not re.fullmatch(NAME_RE, name):
            raise ValueError("rest driver: name must be 1 to 32 letters, digits, _ or -, "
                             "not {!r}".format(name))
        if type(channels) is not int or not 1 <= channels <= NUM_CHANNELS_MAX:
            raise ValueError("rest driver: channels must be 1 to {}, not {!r}".format(
                NUM_CHANNELS_MAX, channels))

        drivers = []
        for ch in range(channels):
            _driver = Rest(name, ch, self.logger)
            drivers.append({"id": ch,
                            "version": VERSION,
                            "hwdrv": _driver,
                            "unique_id": "{}.{}".format(name, ch),
                            "claim": "rest:{}".format(name),
                            "play": _driver.jig_closed_detect,
                            "play_poll_sec": PLAY_POLL_SEC,
                            "rest": _driver,
                            "close": None})

        pub_notice("HWDriver:{}: target {}, {} channels".format(self.SFN, name, channels),
                   sender="{}.{}".format(self.SFN, __class__.__name__))
        self._num_chan = channels
        return channels, DRIVER_TYPE, drivers

    def num_channels(self):
        return self._num_chan


# ===============================================================================================
# Debugging code
# - Test your hardware discovery here by running this file from a terminal,
#     $ cd ~/git/scripts
#     $ python -m public.prism.drivers.rest.hwdrv_rest
#   or from PyCharm (be sure to set the working directory as ~/git/scripts, else imports will fail)
# - the purpose is to validate discover_channels() is working
# - ~/git/scripts/core has stand-ins for the Prism core imports, pub_notice() only logs
#
if __name__ == '__main__':
    logging.basicConfig()
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)

    d = HWDriver()
    num_channels, driver_type, drivers = d.discover_channels({"name": "JIG1", "channels": 2})
    logger.info("discover_channels: num channels {}, type {}, drivers {}".format(num_channels,
                                                                                 driver_type,
                                                                                 drivers))
