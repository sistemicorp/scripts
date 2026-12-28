#! /usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2026
Martin Guthrie

REST clients of one channel, see README.md.

Prism has the web server.  It calls the "RestChannel" methods when a client sends
something and when a run starts, moves to the next item and ends.  The test code
calls the "test program" methods.  They run on different threads.
"""
import collections
import copy
import json
import secrets
import threading
import time

from core.const import REST_STATE

VERSION = "0.2.0"
DRIVER_TYPE = "REST"

MESSAGES_MAX = 100
RUNS_KEPT = 10  # finished runs a client can still read
RUN_ID_BYTES = 8
RESULT_MAX_BYTES = 1024 * 1024
WAIT_POLL_SEC = 0.2  # how often get_message() looks for an abort


class Run:
    """ One run of the channel, status() has what a client can read """

    def __init__(self, state, data=None, run=None):
        self.run = run or secrets.token_hex(RUN_ID_BYTES)
        self.data = data
        self.state = state
        self.module = None
        self.item = None
        self.result = None
        self.ruid = None
        self.script_result = None

    def status(self):
        return {"run": self.run, "state": self.state, "module": self.module, "item": self.item,
                "result": self.result, "ruid": self.ruid, "script_result": self.script_result}


class Rest(object):

    def __init__(self, name, channel, logger):
        self.name = name  # target name, a client uses it to find the script
        self.logger = logger
        self._where = "target {}, channel {}".format(name, channel)
        self._cond = threading.Condition()
        self._current = None  # Run that is STARTING or RUNNING
        self._finished = collections.deque(maxlen=RUNS_KEPT)
        self._messages = collections.deque()  # (item or None, data)
        self._jig_opened = False  # jig_closed_detect() returned False since the last start
        self._play_sent = False  # jig_closed_detect() returned True for the current run

    # ---------------------------------------------------------------------------------------------
    # Test program API

    def get_play_data(self):
        """ The data the client sent to start this run
        :return: any JSON value, None if there is none or REST did not start this run
        """
        with self._cond:
            return copy.deepcopy(self._current.data) if self._current else None

    def get_message(self, timeout=10, aborted=None):
        """ Wait for the next message, oldest first
        :param timeout: seconds, make the item's timeout longer
        :param aborted: pass self.aborted, so an item that is stopped does not keep waiting
        :return: {"success": True, "data": <any JSON value>}, or
                 {"success": False, "data": None, "err": "Timeout" | "Aborted"}
        """
        end = time.monotonic() + timeout
        with self._cond:
            while True:
                if aborted is not None and aborted.is_set():
                    return {"success": False, "data": None, "err": "Aborted"}
                if self._messages:
                    return {"success": True, "data": self._messages.popleft()[1]}
                left = end - time.monotonic()
                if left <= 0:
                    return {"success": False, "data": None, "err": "Timeout"}
                self._cond.wait(min(left, WAIT_POLL_SEC))

    def set_result(self, data):
        """ Set the script_result of this run, clients can read it right away.
        Call it again to replace it.  It is not added to the result record.
        :param data: any JSON value up to RESULT_MAX_BYTES, else ValueError is raised
        """
        try:
            text = json.dumps(data, allow_nan=False, ensure_ascii=False)
            size = len(text.encode())
        except (TypeError, ValueError, RecursionError) as e:
            raise ValueError("the result is not valid JSON: {}".format(e)) from e
        if size > RESULT_MAX_BYTES:
            raise ValueError("the result is {} bytes, max {}".format(size, RESULT_MAX_BYTES))
        with self._cond:
            if self._current is None:  # prism_dev.py has no runs
                self.logger.warning("{}: no run, result not kept".format(self._where))
                return
            self._current.script_result = json.loads(text)
        self.logger.info("{}: result set, {} bytes".format(self._where, size))

    # ---------------------------------------------------------------------------------------------
    # Prism player function

    def jig_closed_detect(self):
        """ True once for each accepted play.  Prism starts the channel when this changes
        from False to True, so it returns False first """
        with self._cond:
            closed = (self._jig_opened and not self._play_sent
                      and self._current is not None
                      and self._current.state == REST_STATE.STARTING)
            self._jig_opened = not closed
            self._play_sent = self._play_sent or closed
            return closed

    # ---------------------------------------------------------------------------------------------
    # RestChannel, called by Prism

    def play(self, data, run=None):
        """
        :param run: run ID to use, Prism has made it if a client loaded the script
        :return: run ID, None if the last run has not ended
        """
        with self._cond:
            if self._current is not None:
                return None
            self._begin(REST_STATE.STARTING, data, run)
            return self._current.run

    def message(self, run, data, item=None):
        """ :return: (queued, dropped), None if the run, or its item, is not running """
        with self._cond:
            current = self._current
            if (current is None or current.run != run or current.state != REST_STATE.RUNNING
                    or item not in (None, current.item)):
                return None
            self._messages.append((item, data))
            dropped = 0
            while len(self._messages) > MESSAGES_MAX:
                self._messages.popleft()
                dropped += 1
            if dropped:
                self.logger.warning("{}: message queue is full, dropped the oldest".format(
                    self._where))
            self._cond.notify_all()
            return len(self._messages), dropped

    def on_start(self):
        with self._cond:
            if self._current is None:  # started by the operator or a jig switch
                self._begin(REST_STATE.RUNNING)
            self._current.state = REST_STATE.RUNNING

    def on_item(self, module, item):
        with self._cond:
            kept = [m for m in self._messages if m[0] is None]
            unread = len(self._messages) - len(kept)
            if unread:
                self.logger.warning("{}: removed {} unread messages for {}".format(
                    self._where, unread, self._current.item))
            self._messages = collections.deque(kept)
            self._current.module, self._current.item = module, item

    def on_end(self, result, ruid):
        with self._cond:
            self.logger.info("{}: run ended, cleared {} unread messages".format(
                self._where, len(self._messages)))
            self._messages.clear()
            current, self._current = self._current, None
            current.state, current.result, current.ruid = REST_STATE.DONE, result, ruid
            current.module = current.item = None
            self._finished.append(current)

    def status(self, run=None):
        """ Status of a run, the latest if None.  None if there is no such run """
        with self._cond:
            runs = list(self._finished) + ([self._current] if self._current else [])
            found = [r for r in runs if run in (None, r.run)]
            return found[-1].status() if found else None

    def _begin(self, state, data=None, run=None):
        self._current = Run(state, data, run)
        self._play_sent = False
