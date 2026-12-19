#! /usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2023
Martin Guthrie

"""
import datetime
import logging
from core.test_item import TestItem
from public.prism.api import ResultAPI


from public.prism.drivers.fake.Fake import DRIVER_TYPE
from public.prism.drivers.ble_listener.BLEListener import DRIVER_TYPE as BLE_DRIVER_TYPE


# file and class name must match
class tstBLExx(TestItem):

    DEMO_TIME_DELAY = 1.0
    DEMO_TIME_RND_ENABLE = 1

    def __init__(self, controller, chan, shared_state):
        super().__init__(controller, chan, shared_state)
        self.logger = logging.getLogger("tstBLExx.{}".format(self.chan))

        self.hw_fake = None
        self.hw_ble = None

    def TST000_SETUP(self):
        """  Setup up for testing
        - main purpose is to get a local handle to the connected hardware
        - store the ID of the hardware for tracking purposes

            {"id": "TST000_SETUP",           "enable": true },

        """
        ctx = self.item_start()  # always first line of test

        # get instance of the hardware created by HWDriver:discover_channels()
        # per the script, the fake hw driver is used (see script config:drivers section)
        # drivers are stored in the shared_state and are retrieved as,
        drivers = self.shared_state.get_drivers(self.chan, type=DRIVER_TYPE)
        self.logger.info(drivers)  # review this output to see HW attributes
        self.hw_fake = drivers[0]["obj"]["hwdrv"]  # instance of ./drivers/fake/Fake.py:Fake

        drivers = self.shared_state.get_drivers(self.chan, type=BLE_DRIVER_TYPE)
        self.logger.info(drivers)  # review this output to see HW attributes
        self.hw_ble = drivers[0]["obj"]["hwdrv"]

        self.item_end()  # always last line of test

    def TST990_TEARDOWN(self):
        """  Always called at the end of testing
        - process any cleanup, closing, etc

            {"id": "TST990_TEARDOWN",        "enable": true },

        """
        ctx = self.item_start()  # always first line of test
        self.item_end()  # always last line of test

    def TST010_ble(self):
        """ Measurement example, simplest example

        {"id": "TST010_ble",            "enable": true, "min": -90, "max": 0, "timeout": 30},

        """
        ctx = self.item_start()   # always first line of test
        # only devices seen during this item count, an older advertisement may be from a
        # unit tested before that is now off.  A unit nearby that is still advertising
        # matches too, use address= when the DUT address is known, see is_uid_present()
        started = datetime.datetime.now()

        uid_to_find = "abbaff00-e56a-484c-b832-8b17cf6cbfe8"

        polling, found = 20, False
        while polling and not found:
            polling -= 1  # limit polling
            self.logger.debug(f"polling for {uid_to_find}, attempts left {polling}...")

            success, ad = self.hw_ble.is_uid_present(uid_to_find, since=started)
            if not success:
                self.logger.error("ble driver error")
                self.log_bullet("INTERNAL ERROR")
                self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)  # always last line of test
                return

            if ad is not None:
                found = True
                break

            if not self.sleep(1.0):
                break  # item timed out or was aborted

        if not found:
            self.logger.info("BLE device not found")
            self.item_end(ResultAPI.RECORD_RESULT_FAIL)  # always last line of test
            return

        self.logger.info(ad)
        success, _result, _bullet = ctx.record.measurement(None,
                                                           ad["rssi"],
                                                           ResultAPI.UNIT_DB,
                                                           ctx.item.min,
                                                           ctx.item.max)

        self.log_bullet(_bullet)
        self.item_end(_result)  # always last line of test
