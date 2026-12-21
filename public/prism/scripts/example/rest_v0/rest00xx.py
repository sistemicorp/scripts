#! /usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2026
Martin Guthrie

"""
import logging
from core.test_item import TestItem
from public.prism.api import ResultAPI

from public.prism.drivers.rest.Rest import DRIVER_TYPE


# file and class name must match
class rest00xx(TestItem):

    # Database key values slot assignments (0-4)
    KEY_SLOT_FIRMWARE = 0

    def __init__(self, controller, chan, shared_state):
        super().__init__(controller, chan, shared_state)
        self.logger = logging.getLogger("rest00xx.{}".format(self.chan))
        self.rest = None

    def TST000_SETUP(self):
        """  Get the REST driver of this channel

            {"id": "TST000_SETUP",      "enable": true },

        """
        ctx = self.item_start()  # always first line of test

        drivers = self.shared_state.get_drivers(self.chan, type=DRIVER_TYPE)
        self.rest = drivers[0]["obj"]["hwdrv"]

        self.item_end()  # always last line of test

    def TST010_start_data(self):
        """  Use the data sent with the start, like {"fw": "1.2.3"}
        - it is None when the operator started the test

            {"id": "TST010_start_data", "enable": true },

        """
        ctx = self.item_start()  # always first line of test

        data = self.rest.get_play_data()
        # a client can send any JSON, so check it
        firmware = data.get("fw") if isinstance(data, dict) else None
        if isinstance(firmware, str):
            self.log_bullet("Firmware: {}".format(firmware))
            ctx.record.add_key("firmware", firmware, slot=self.KEY_SLOT_FIRMWARE)
        else:
            self.log_bullet("No firmware version in the start data")

        self.item_end()  # always last line of test

    def TST020_messages(self):
        """  Wait for a message with a reading, like {"vdd_mv": 3300}, and return a result

            {"id": "TST020_messages",   "enable": true, "timeout": 70, "msg_timeout": 60,
                                        "min": 3200, "max": 3400,
                                        "fail": [ {"fid": "TST020-0", "msg": "No reading ..."},
                                                  {"fid": "TST020-1", "msg": "VDD, check U1"} ] },

        """
        ctx = self.item_start()  # always first line of test

        self.log_bullet("Waiting for a reading")
        msg = self.rest.get_message(timeout=ctx.item.msg_timeout, aborted=self.aborted)
        reading = msg["data"].get("vdd_mv") if isinstance(msg["data"], dict) else None
        if type(reading) not in (int, float):
            self.log_bullet("No reading: {}".format(msg.get("err", "wrong message")))
            ctx.record.fail_msg(ctx.item.fail[0])
            self.item_end(ResultAPI.RECORD_RESULT_FAIL)
            return

        _, _result, _bullet = ctx.record.measurement("vdd", reading, ResultAPI.UNIT_MILLIVOLTS,
                                                     min=ctx.item.min, max=ctx.item.max,
                                                     fail=ctx.item.fail[1])
        self.log_bullet(_bullet)

        # the client reads this as "script_result" when it polls the run
        self.rest.set_result({"vdd_mv": reading, "vdd_result": _result})

        self.item_end(_result)  # always last line of test

    def TST990_TEARDOWN(self):
        """  Always called at the end of testing

            {"id": "TST990_TEARDOWN",   "enable": true },

        """
        ctx = self.item_start()  # always first line of test
        self.item_end()  # always last line of test
