#! /usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2026
Martin Guthrie

"""
import json
import logging
import subprocess

from core.test_item import TestItem
from public.prism.api import ResultAPI


# file and class name must match
class tst_cmd(TestItem):
    """ Run an external command, and record its output as measurements """

    def __init__(self, controller, chan, shared_state):
        super().__init__(controller, chan, shared_state)
        self.logger = logging.getLogger("tst_cmd.{}".format(self.chan))
        self.readings = {}

    def TST000_run_tool(self):
        """ Run the tool, it prints its readings as JSON

        {"id": "TST000_run_tool", "enable": true, "timeout": 40, "cmd_timeout": 30,
                                  "serial": "SN0001",
                                  "cmd": ["python3",
                                          "public/prism/scripts/example/headless_v0/dut_tool.py"],
                                  "fail": [ {"fid": "TST000-0", "msg": "DUT tool failed"} ] },
        """
        ctx = self.item_start()  # always first line of test

        cmd = list(ctx.item.cmd) + ["--serial", ctx.item.serial]
        self.log_bullet("running {}".format(cmd[0]))
        try:
            # Prism cannot interrupt the command, so it has its own timeout
            result = subprocess.run(cmd, capture_output=True, text=True,
                                    timeout=ctx.item.cmd_timeout)
            self.logger.info(result)
            self.readings = json.loads(result.stdout)
            tool_ok = result.returncode == 0

        except (OSError, subprocess.TimeoutExpired, ValueError) as e:
            self.logger.error(e)
            tool_ok = False

        success, _result, _bullet = ctx.record.measurement("tool_ok", tool_ok,
                                                           ResultAPI.UNIT_BOOLEAN,
                                                           fail=ctx.item.fail[0])
        self.log_bullet(_bullet)
        if tool_ok:
            ctx.record.add_key("serial", self.readings["serial"], slot=0)
        self.item_end(_result)  # always last line of test

    def TST010_readings(self):
        """ Record the readings

        {"id": "TST010_readings", "enable": true, "firmware": "1.2.0",
                                  "vdd_min": 3200, "vdd_max": 3400,
                                  "fail": [ {"fid": "TST010-0", "msg": "Wrong firmware"},
                                            {"fid": "TST010-1", "msg": "VDD, check U1"} ] },
        """
        ctx = self.item_start()  # always first line of test

        firmware = self.readings["firmware"]
        wrong = firmware != ctx.item.firmware
        success, _result_fw, _bullet = ctx.record.measurement("firmware",
                                                              firmware,
                                                              ResultAPI.UNIT_STRING,
                                                              force_fail=wrong,
                                                              fail=ctx.item.fail[0])
        self.log_bullet(_bullet)

        success, _result_vdd, _bullet = ctx.record.measurement("vdd",
                                                               self.readings["vdd_mv"],
                                                               ResultAPI.UNIT_MILLIVOLTS,
                                                               ctx.item.vdd_min,
                                                               ctx.item.vdd_max,
                                                               fail=ctx.item.fail[1])
        self.log_bullet(_bullet)
        self.item_end([_result_fw, _result_vdd])  # always last line of test

    def TST990_TEARDOWN(self):
        """ Always called at the end of testing

        {"id": "TST990_TEARDOWN", "enable": true }
        """
        ctx = self.item_start()  # always first line of test
        self.item_end()  # always last line of test
