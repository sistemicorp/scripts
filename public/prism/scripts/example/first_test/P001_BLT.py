#! /usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2026
Martin Guthrie

"""
import logging
from core.test_item import TestItem
from public.prism.api import ResultAPI


# file name and class name must match
class P001_BLT(TestItem):
    """ Board Level Test of a pretend board, see Your First Test in the documentation """

    # There is no hardware, these are the readings.  A real test asks a driver.
    PRETEND_MV = {"V3V3": 3310, "V1V8": 1795}

    def __init__(self, controller, chan, shared_state):
        super().__init__(controller, chan, shared_state)
        self.logger = logging.getLogger("P001_BLT.{}".format(self.chan))

    def BLT000_SETUP(self):
        """ Get ready to test: a real test gets its driver here, and turns on the power

            {"id": "BLT000_SETUP", "enable": true },
        """
        ctx = self.item_start()  # always first line of test
        self.item_end()  # always last line of test

    def BLT100_voltage(self):
        """ Measure a rail voltage

            {"id": "BLT100_voltage", "enable": true, "name": "V3V3", "min": 3200, "max": 3400,
                "fail": [{"fid": "BLT100-1", "msg": "V3V3 out of range: check U1"}]},
        """
        ctx = self.item_start()  # always first line of test

        value = self.PRETEND_MV[ctx.item.name]
        _, result, bullet = ctx.record.measurement(ctx.item.name, value, ResultAPI.UNIT_MILLIVOLTS,
                                                   min=ctx.item.min, max=ctx.item.max,
                                                   fail=ctx.item.fail[0])
        self.log_bullet(bullet)
        self.item_end(result)  # always last line of test

    def BLT990_TEARDOWN(self):
        """ Always runs last, also after a fail: a real test turns off the power here

            {"id": "BLT990_TEARDOWN", "enable": true }
        """
        ctx = self.item_start()  # always first line of test
        self.item_end()  # always last line of test
