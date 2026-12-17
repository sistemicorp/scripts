#! /usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2026

Run a command line tool (like a programmer CLI) with a timeout.

Prism cannot interrupt a test item that is blocked in a driver call, see "Timeouts and Aborts"
in the docs.  A tool that hangs (a probe that stops responding, a USB deadlock) would hold the
channel until the tool exits.  run_cmd() stops the tool after timeout seconds instead, and
returns a failed result the caller already knows how to handle.
"""
import subprocess

# returncode of a command stopped by its timeout, like the timeout(1) shell command
RC_TIMEOUT = 124


def _text(output):
    """ TimeoutExpired output is bytes, even with text=True """
    if output is None:
        return ""
    if isinstance(output, bytes):
        return output.decode("utf-8", errors="replace")
    return output


def run_cmd(cmd, timeout, **kwargs):
    """ subprocess.run(cmd), capturing text output, stopped after timeout seconds

    :param cmd: <list> command and arguments
    :param timeout: <float> seconds, None waits forever
    :param kwargs: more subprocess.run() arguments, like env
    :return: subprocess.CompletedProcess, returncode RC_TIMEOUT if the command was stopped
             by the timeout, and stderr ends with a line saying so
    """
    try:
        return subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=timeout,
                              **kwargs)
    except subprocess.TimeoutExpired as e:
        stderr = _text(e.stderr)
        if stderr and not stderr.endswith("\n"):
            stderr += "\n"
        stderr += f"{cmd[0]} did not finish within {timeout} seconds, stopped\n"
        return subprocess.CompletedProcess(cmd, RC_TIMEOUT, _text(e.stdout), stderr)
