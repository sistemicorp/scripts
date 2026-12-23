#! /usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2019-2025
Martin Guthrie

"""
import logging
from core.test_item import TestItem
from public.prism.api import ResultAPI
import random
import string
import copy


from public.prism.drivers.fake.Fake import DRIVER_TYPE


# file and class name must match
class tst00xx(TestItem):

    DEMO_TIME_DELAY = 1.0
    DEMO_TIME_RND_ENABLE = 1

    def __init__(self, controller, chan, shared_state):
        super().__init__(controller, chan, shared_state)
        self.logger = logging.getLogger("tst00xx.{}".format(self.chan))

        # ------------------------------------------------------------------------
        # API Reference:
        #
        # from prod_0.scr:
        #   {"id": "TST020_meas_fail", "enable": true, "min": 0, "max": 10,
        #    "fail": [ {"fid": "TST020-1", "msg": "Component apple R1"},
        #              {"fid": "TST020-2", "msg": "Component banana R1"}] },
        #
        # ctx = self.item_start()  # always first line of test
        #  - ctx (context) is a namespace of content from the test script,
        #    returned as a python dict,
        #  - ctx.config = script config section
        #  - ctx.item = {"id": "TST020_meas_fail", "enable": True, "min": 0, "max": 10,
        #                "fail": [...]}
        #  - ctx.item.max = 10
        #  - ctx.item.get("max", 10)  # with a default, when the field may be missing
        #  - ctx.options = { "fail_fast": False }
        #  - ctx.options.fail_fast = <True|False>
        #  - ctx.fail_fast = <True|False>
        #    From script "config" (lower precedence) "options" (higher)
        #
        #  - record functions
        #    - ctx.record.measurement(name, value, unit, min=None, max=None, fail=None)
        #      - name: name of the measurement, should be unique per test item
        #      - unit: from ResultAPI.UNIT_*
        #      - fail: script fail entry, ctx.item.fail[i], recorded if the measurement fails
        #
        #    - ctx.record.add_key("name", value, slot=0)
        #      - slot is 0-4, Lente shows slot 0 in summary results
        #      - keys become (additional) indexes in the Lente database
        #      - key assignment to slot number should be standardized within organization
        #    - ctx.record.get_keys()
        #      - get all previously stored keys
        #
        #    - ctx.record.fail_msg(msg)
        #      - add a fail message to the record, when the fail is not from one measurement
        #
        # self.chan  # this channel (0-7)
        #
        # self.shared_state  # instance of the shared state across all running test jigs
        #
        # self.timeout
        #   - boolean indicating if a timeout has occurred
        #   - use self.timeout_start() to restart the running timer
        #     - provide optional new value (float seconds)
        #
        # self.sleep(seconds)
        #   - use instead of time.sleep(), ends early if the item times out or is aborted
        #   - returns True if the full time elapsed, False if the item was stopped
        #
        # self.check_abort()
        #   - call in while/for loops, ends the item if it timed out or was aborted
        #   - release held resources with `with` or try/finally (see TST070_rsrc_lock)
        #
        # self.item_end([result[s]]) # always last line of test
        #  - result is one of ResultAPI.RECORD_* constants
        #  - result may be a list or a single instance
        #  - called without arguments, the result is ResultAPI.RECORD_RESULT_PASS
        #
        # Notes
        #
        # 1) Test Item Timeout
        #    - every test time is guarded by a timeout which has a default of
        #      ResultAPI.TESTITEM_TIMEOUT Sec.
        #    - this value can be overridden by adding '"timeout": <value>' to the test item
        #      in the script
        #    - if the timeout expires, it is considered a Fail, even if it is
        #      on a user input item.  The test script will fail.
        #    - Prism cannot interrupt your code; loops (while/for) and waits for long running
        #      tasks must use self.check_abort() and self.sleep() so the item stops on timeout
        #
        self.hw_fake = None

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

        # record the (unique) ID of the (Fake) hardware.
        success, _result, _bullet = ctx.record.measurement("id",
                                                           self.hw_fake.unique_id(),
                                                           ResultAPI.UNIT_STRING,
                                                           None,
                                                           None)

        self.log_bullet(_bullet)
        self.item_end(_result)  # always last line of test

    def TST990_TEARDOWN(self):
        """  Always called at the end of testing
        - process any cleanup, closing, etc
        - if there was a FAIL of an earlier test item, this is STILL called

            {"id": "TST990_TEARDOWN",        "enable": true },

        """
        ctx = self.item_start()  # always first line of test

        # play sound based on whether passing or failing
        # NOTE: playing these sounds could have also been placed
        #       in the driver that implements player show_pass_fail()
        # hw_fake is None if TST000_SETUP did not get that far
        meta_result = ctx.record.record_meta_get_result()
        if self.hw_fake is None:
            self.log_bullet("no fake hardware to play a sound")
        elif meta_result == ResultAPI.RECORD_RESULT_PASS:
            self.hw_fake.play_sound(True)
        else:
            self.hw_fake.play_sound(False)

        self.item_end()  # always last line of test

    def TST010_meas(self):
        """ Measurement example, simplest example

        {"id": "TST010_meas",    "enable": true, "min": 0, "max": 10,
                                 "fail": [ {"fid": "TST010-1", "msg": "Component apple R1"}] },

        """
        ctx = self.item_start()   # always first line of test
        fail = ctx.item.get("fail")  # optional

        adc_measurement = self.hw_fake.adc_read()
        success, _result, _bullet = ctx.record.measurement("apples",
                                                           adc_measurement,
                                                           ResultAPI.UNIT_DB,
                                                           ctx.item.min,
                                                           ctx.item.max,
                                                           fail=fail[0] if fail else None)

        self.log_bullet(_bullet)
        self.item_end(_result)  # always last line of test

    def TST020_meas_fail(self):
        """ Measurement example, with multiple failure messages
        - example of taking multiple measurements, and sending as a list of results
        - example of measurement indicating possible failed components

        {"id": "TST020_meas_fail",    "enable": true, "min": 0, "max": 10,
                                 "fail": [ {"fid": "TST020-1", "msg": "Component apple R1"},
                                           {"fid": "TST020-2", "msg": "Component banana R1"}] },
        """
        ctx = self.item_start()   # always first line of test

        self.sleep(self.DEMO_TIME_DELAY * random.random() * self.DEMO_TIME_RND_ENABLE)

        FAIL_APPLE = 0  # indexes into the "fail" list, just for code readability
        FAIL_BANANNA = 1

        measurement_results = []  # list for all the coming measurements...

        # Apples measurement...
        adc_measurement = self.hw_fake.adc_read()
        success, _result, _bullet = ctx.record.measurement("apples",
                                                           adc_measurement,
                                                           ResultAPI.UNIT_DB,
                                                           ctx.item.min,
                                                           ctx.item.max,
                                                           fail=ctx.item.fail[FAIL_APPLE])
        if not success:
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        self.log_bullet(_bullet)
        measurement_results.append(_result)

        # Bananas measurement...
        adc_measurement = self.hw_fake.adc_read()
        success, _result, _bullet = ctx.record.measurement("bananas",
                                                           adc_measurement,
                                                           ResultAPI.UNIT_DB,
                                                           ctx.item.min,
                                                           ctx.item.max,
                                                           fail=ctx.item.fail[FAIL_BANANNA])
        if not success:
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        self.log_bullet(_bullet)
        measurement_results.append(_result)

        # Note that we can send a list of measurements
        self.item_end(item_result_state=measurement_results)  # always last line of test

    def TST030_skip(self):
        """ Example of an item that is skipped

        {"id": "TST030_skip",           "enable": false },
        """
        ctx = self.item_start()   # always first line of test
        # this is a skipped test for testing, in some scripts

        self.log_bullet("Was I skipped?")

        self.sleep(self.DEMO_TIME_DELAY * random.random() * self.DEMO_TIME_RND_ENABLE)

        self.item_end()  # always last line of test

    def TST040_buttons(self):
        """ Select one of three buttons
        - capture the button index in the test record

        {"id": "TST040_buttons",        "enable": true, "timeout": 20 },
        """
        ctx = self.item_start()   # always first line of test

        self.log_bullet("Please press a button!")

        # make two random to confirm GUI button label is updated
        _two = "two {:3.2f}".format(random.random())
        self.log_bullet(_two)
        buttons = ["one", _two, "three"]
        # the prompt has its own timeout (default 10 seconds), use the item's
        timeout = ctx.item.get("timeout", ctx.options.get("timeout", ResultAPI.TESTITEM_TIMEOUT))
        user_select = self.input_button(buttons, timeout=timeout)
        if user_select["success"]:
            b_idx = user_select["button"]
            self.log_bullet("{} was pressed!".format(buttons[b_idx]))
            _, _result, _bullet = ctx.record.measurement("button", b_idx, ResultAPI.UNIT_INT)
            self.log_bullet(_bullet)
        else:
            _result = ResultAPI.RECORD_RESULT_FAIL
            self.log_bullet(user_select.get("err", "UNKNOWN ERROR"))

        self.item_end(_result)  # always last line of test

    def TST050_key_add(self):
        """ How use of keys: keys are things like serial numbers.
        - every call to ctx.record.add_key(k,v) adds the "k:v" to the next available
          key# in the record, you can force the slot though.  It depends how you will
          manage the keys in the final database; either by convention force every slot
          to represent a specific thing (preferred), or search all keys for the 'k' you want.

        {"id": "TST050_key_add",         "enable": true },
        """
        ctx = self.item_start()   # always first line of test

        self.sleep(self.DEMO_TIME_DELAY * random.random() * self.DEMO_TIME_RND_ENABLE)

        value = random.randint(0, 100)
        ctx.record.add_key("value", value, slot=0)
        self.log_bullet("added key value: {}".format(value))

        self.item_end()  # always last line of test

    def TST060_key_get(self):
        """ How use of keys works
        - retrieve a previous key, otherwise fail test

        {"id": "TST060_key_get",         "enable": true },
        """
        ctx = self.item_start()  # always first line of test

        self.sleep(self.DEMO_TIME_DELAY * random.random() * self.DEMO_TIME_RND_ENABLE)

        keys = ctx.record.get_keys()
        if not keys.get("key0", False):
            self.log_bullet("ERROR key[0]: {}".format("NOT FOUND!"))
            self.item_end(ResultAPI.RECORD_RESULT_FAIL)  # always last line of test
            return

        self.log_bullet("got key[0]: {}".format(keys.get("key0", "NOT FOUND!")))
        self.item_end()  # always last line of test

    def TST070_rsrc_lock(self):
        """ Demonstrate locking of a resource in shared_state
        - lock a resource for some time, and then release
        - note the hold time comes from the test script
        - this is useful for a piece of test equipment that is shared across channels

        {"id": "TST070_rsrc_lock",       "enable": true, "hold_time": 1, "timeout": 60 },
        """
        ctx = self.item_start()  # always first line of test

        hold_time = ctx.item.get("hold_time", 5)  # a safe way to get parms, a default backup

        self.log_bullet("waiting for my_resource...")
        with self.shared_lock("my_resource"):  # released even if the item is stopped
            while hold_time:
                self.log_bullet("my_resource is locked for {} seconds".format(
                    hold_time), ovrwrite_last_line=True)
                if not self.sleep(1):
                    break  # item timed out or was aborted
                hold_time -= 1
        self.log_bullet("my_resource is free")

        self.item_end()  # always last line of test

    def TST080_hw_driver(self):
        """ How to get a driver that was initialized when script was loaded
        - when the script is loaded, HW driver are initialized and stored in the shared
          state.  The format of the return data is,

          {"channel": idx, "type": type, "obj": d}
          where d:  {'id': <int>, "version": <version>, <"key": "value">, ...}

        - how the "obj" field depends on the HW driver
        """
        ctx = self.item_start()  # always first line of test

        self.sleep(self.DEMO_TIME_DELAY * random.random() * self.DEMO_TIME_RND_ENABLE)

        drivers = self.shared_get_drivers()
        for driver in drivers:
            self.log_bullet("found driver: {} {} {}".format(driver["type"],
                                                            driver["obj"]["id"],
                                                            driver["obj"]["version"]))

        self.item_end()  # always last line of test

    def TST090_text_input(self):
        """ Text Input Box
        - input text boxes in production are probably a bad idea unless the data
          is coming from a scanner.  User input error correction is not something
          scalable in production setting.

        {"id": "TST090_text_input",      "enable": true, "timeout": 20 },

        """
        ctx = self.item_start()   # always first line of test

        self.log_bullet("Please Enter Text!")

        # the prompt has its own timeout (default 10 seconds), use the item's
        timeout = ctx.item.get("timeout", ctx.options.get("timeout", ResultAPI.TESTITEM_TIMEOUT))
        user_text = self.input_textbox("Enter Some Text:", "change", timeout=timeout)
        if user_text["success"]:
            self.log_bullet("Text: {}".format(user_text["textbox"]))
            # Note: ResultAPI.UNIT_STRING is used to format the measurement correctly in JSON
            _, _result, _bullet = ctx.record.measurement(
                "input", user_text["textbox"], ResultAPI.UNIT_STRING)
            # qualify the text here, and override _result if required

        else:
            # operator probably times out...
            _result = ResultAPI.RECORD_RESULT_FAIL
            self.log_bullet(user_text.get("err", "UNKNOWN ERROR"))

        self.item_end(_result)  # always last line of test

    def TST100_log_progress(self):
        """ Demo a log bullet with increasing percent

        {"id": "TST100_log_progress", "enable": true, "timeout": 15 },

        """
        ctx = self.item_start()  # always first line of test

        percent = 0
        while percent <= 100:
            self.check_abort()  # ends the item here if it timed out or was aborted
            bar = "#" * int(40 * percent / 100)
            msg = "Completed {:3d}% {}".format(percent, bar)
            self.log_bullet(msg, ovrwrite_last_line=True)
            self.sleep(self.DEMO_TIME_DELAY * random.random() * self.DEMO_TIME_RND_ENABLE)
            percent += 10

        self.item_end()  # always last line of test

    def TST110_blob_unknown(self):
        """ Blob Unknown
        - create a string of random characters using BLOB_UNKNOWN

            {"id": "TST110_blob_unknown",    "enable": true },
        """
        ctx = self.item_start()   # always first line of test

        # always copy a BLOB_* template, never change ResultAPI's own dict
        myBlob = copy.deepcopy(ResultAPI.BLOB_UNKNOWN)
        # key 'data' is automatically created, or you may add your own keys
        myBlob["data"] = ''.join(random.choice(string.ascii_lowercase) for x in range(1000))
        # myBlob["my_other_key"] = json.dumps(dict(k1="data1", k2=1.23))
        success, msg = ctx.record.blob("random", myBlob)
        if not success:
            self.logger.error(msg)
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        self.item_end()  # always last line of test

    def TST120_blob_xy(self):
        """ Blob XY Plots

        An example of creating a waveform, with a template to fit
        - testing wave fitting the template is beyond the scope of this example

        {"id": "TST120_blob_xy",    "enable": true },
        """
        ctx = self.item_start()   # always first line of test
        from numpy import sin, arange

        # always copy a BLOB_* template, never change ResultAPI's own dict
        myPlotFigure = copy.deepcopy(ResultAPI.BLOB_BOKEH_FIGURE)
        myPlotFigure["title"] = "Voltage vs Current"
        myPlotFigure["x_axis_label"] = "Current"
        myPlotFigure["y_axis_label"] = "Voltage"

        myPlotBlob = copy.deepcopy(ResultAPI.BLOB_PLOTXY)
        myPlotBlob["BLOB_BOKEH_FIGURE"] = myPlotFigure

        # this is the waveform, could come from a scope, artificially generated example
        myPlot = copy.deepcopy(ResultAPI.BLOB_PLOTXY_PLOT)
        myPlot["legend"] = "sin wave"
        myPlot["x"] = arange(0, 3.2, 0.05).tolist()  # hundreds of data points...
        myPlot["y"] = sin(myPlot["x"]).tolist()
        myPlotBlob["plots"].append(myPlot)

        # upper template
        myPlot = copy.deepcopy(ResultAPI.BLOB_PLOTXY_PLOT)
        myPlot["legend"] = "upper"
        myPlot["x"] = [0.0, 1.0, 2.2, 3.2]
        myPlot["y"] = [0.1, 1.1, 1.1, 0.1]
        myPlotBlob["plots"].append(myPlot)

        # lower template
        myPlot = copy.deepcopy(ResultAPI.BLOB_PLOTXY_PLOT)
        myPlot["legend"] = "lower"
        myPlot["x"] = [0.1, 1.3, 1.8, 3.0]
        myPlot["y"] = [0.0, 0.9, 0.9, 0.0]
        myPlotBlob["plots"].append(myPlot)

        # save the blob of data
        success, msg = ctx.record.blob("sin", myPlotBlob)
        if not success:
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        # here (the measurement) would be code to determine if waveform fits into template
        within_template = True  # or False

        # store measurement result
        success, _result, _bullet = ctx.record.measurement(
            "template", within_template, ResultAPI.UNIT_BOOLEAN)
        self.log_bullet(_bullet)

        self.item_end(_result)  # always last line of test

    def TST130_jsonb(self):
        """ postgres JSONB object example

        {"id": "TST130_jsonb",          "enable": true },
        """
        ctx = self.item_start()   # always first line of test

        my_jsonb = {"serialNum": 123456789}
        jsonb = ctx.record.getCustomJSONB()
        jsonb.update(my_jsonb)
        success, msg = ctx.record.setCustomJSONB(jsonb)
        if not success:
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        self.item_end()  # always last line of test
