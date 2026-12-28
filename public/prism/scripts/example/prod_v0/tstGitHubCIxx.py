#! /usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2019-2026
Andrew Oaks

"""
import logging
import os
from core.test_item import TestItem
from public.prism.api import ResultAPI

from public.prism.drivers.rest.Rest import DRIVER_TYPE


# file and class name must match
class tstGitHubCIxx(TestItem):

    # Database key values slot assignments (0-4)
    KEY_SLOT_COMMIT_HASH = 0

    def __init__(self, controller, chan, shared_state):
        super().__init__(controller, chan, shared_state)
        self.logger = logging.getLogger("tst00xx.{}".format(self.chan))

        self.rest = None
        self.start_data = {}

    def _report_error(self, reason):
        """ The workflow job shows the reason """
        self.logger.error(reason)
        self.log_bullet(f"ERROR: {reason}")
        self.rest.set_result({"error": reason})

    def TST000_SETUP(self):
        """  Get the REST driver, and the data the GitHub workflow sent with the start,
        {"artifact": <path in public>, "commit": <hash>}

            {"id": "TST000_SETUP",           "enable": true },

        """
        ctx = self.item_start()  # always first line of test

        drivers = self.shared_state.get_drivers(self.chan, type=DRIVER_TYPE)
        self.rest = drivers[0]["obj"]["hwdrv"]

        data = self.rest.get_play_data()
        if not isinstance(data, dict):
            self._report_error("not started by the GitHub workflow")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return
        self.start_data = data

        self.item_end(ResultAPI.RECORD_RESULT_PASS)  # always last line of test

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

        self.item_end(ResultAPI.RECORD_RESULT_PASS)  # always last line of test

    def TST010_key_add(self):
        """ Example of adding the commit hash to the test record for tracking purposes

        {"id": "TST010_key_add",         "enable": true },
        """
        ctx = self.item_start()   # always first line of test

        commit = self.start_data.get("commit")
        if not commit:
            self._report_error("no commit in the start data")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        self.log_bullet(f"Commit hash: {commit}")
        ctx.record.add_key("commit_hash", commit, slot=self.KEY_SLOT_COMMIT_HASH)

        self.item_end(ResultAPI.RECORD_RESULT_PASS)  # always last line of test

    def TST020_use_artifact(self):
        """  Example of using the artifact downloaded from GitHub in a test

            {"id": "TST020_use_artifact", "enable": true, "artifact_dir": "public/actions-runner"},

        """
        ctx = self.item_start()  # always first line of test

        artifact_dir = os.path.realpath(ctx.item.artifact_dir)
        artifact_path = os.path.realpath(
            os.path.join("public", str(self.start_data.get("artifact", ""))))
        self.log_bullet(f"Artifact: {os.path.basename(artifact_path)}")
        if not artifact_path.startswith(artifact_dir + os.sep):
            self._report_error(f"artifact {artifact_path} is not in {artifact_dir}")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        # Do something with the artifact file
        try:
            with open(artifact_path, "r") as f:
                artifact_content = f.read()
        except (OSError, UnicodeDecodeError) as e:
            self._report_error(f"can't read the artifact: {e}")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return
        self.log_bullet(f"Artifact content: {artifact_content}")
        # the workflow job shows this
        self.rest.set_result({"artifact": os.path.basename(artifact_path),
                              "characters": len(artifact_content)})

        self.item_end(ResultAPI.RECORD_RESULT_PASS)  # always last line of test
