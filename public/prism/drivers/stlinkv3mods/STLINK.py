#! /usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2025
Martin Guthrie

"""
import os
import re
import logging
import threading
import signal
import subprocess


DRIVER_TYPE = "STLINKV3MODS"

# STM32CubeProgrammer is installed per station, see README.md
STLINK_CLI_PATH = './public/tools/STM32CubeProgrammer/bin/STM32_Programmer_CLI'


# returncode of a command stopped by its timeout, like the timeout(1) shell command
RC_TIMEOUT = 124


def run_cmd(cmd, timeout, **kwargs):
    """ Run STM32_Programmer_CLI, capturing its text output, stopped after timeout seconds
    - Prism can not interrupt a test item that is blocked in a driver call, a
      STM32_Programmer_CLI that hangs (a probe that stops answering) would hold the channel
      until it exits
    - the tool runs in its own process group, a timeout (or an exception while waiting, like
      Ctrl-C) stops the group, so no part of it is left running holding the probe
    - kept in this driver so the driver folder stands alone

    :param cmd: <list> command and arguments
    :param timeout: <float> seconds, None waits forever
    :param kwargs: more subprocess.Popen() arguments, like env
    :return: subprocess.CompletedProcess, returncode RC_TIMEOUT if the command was stopped
             by the timeout, and stderr ends with a line saying so
    """
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            start_new_session=True, **kwargs)
    try:
        stdout, stderr = proc.communicate(timeout=timeout)

    except subprocess.TimeoutExpired:
        stdout, stderr = _stop(proc)
        if stderr and not stderr.endswith("\n"):
            stderr += "\n"
        stderr += f"{cmd[0]} did not finish within {timeout} seconds, stopped\n"
        return subprocess.CompletedProcess(cmd, RC_TIMEOUT, stdout, stderr)

    except BaseException:
        _stop(proc)
        raise

    return subprocess.CompletedProcess(cmd, proc.returncode, stdout, stderr)


def _stop(proc):
    """ Stop the process group of proc, :return: stdout, stderr read so far """
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass  # already exited
    try:
        stdout, stderr = proc.communicate(timeout=5)
    except subprocess.TimeoutExpired:
        stdout, stderr = "", ""
    return stdout or "", stderr or ""


def cli_version():
    """ check STM32CubeProgrammer CLI is installed and runs

    :return: <True/False>, <version string or error message>
    """
    try:
        result = subprocess.run([STLINK_CLI_PATH, "--version"], capture_output=True,
                                text=True, check=False, timeout=30)
    except FileNotFoundError:
        return False, (f"{STLINK_CLI_PATH} not found, install STM32CubeProgrammer, "
                       "see drivers/stlinkv3mods/README.md")
    except Exception as e:
        return False, f"{STLINK_CLI_PATH} failed: {e}"

    if result.returncode != 0:
        return False, f"{STLINK_CLI_PATH} rc {result.returncode}: {result.stderr.strip()}"

    match = re.search(r"STM32CubeProgrammer version: (\S+)", result.stdout)
    if not match:
        return False, f"{STLINK_CLI_PATH} version not found in output"

    return True, match.group(1)


class STLINKprog:
    """ STLink V3MODS Prog Tool driver
    - executes the subprocess commands
    """
    STLINK_CLI_PATH = STLINK_CLI_PATH
    # STM32_Programmer_CLI is stopped if it runs longer, see run_cmd()
    VERSION_TIMEOUT_S = 30.0
    TIMEOUT_S = 60.0

    def __init__(self, serial_num, timeout_s=TIMEOUT_S):
        """ init

        :param serial_num: STLINK probe serial number
        :param timeout_s: default seconds a cli_cmd() may run, keep it shorter than the
                          test item timeout so a hung command fails the item
        """
        self.lock = threading.Lock()
        self.logger = logging.getLogger()
        self.serial_num = serial_num
        self.timeout_s = timeout_s

    def init(self):
        """ init
        - nothing to do
        :return: <True/False>
        """
        return True

    def close(self):
        """  Close connection
        - nothing to do
        :return:
        """
        return True

    # ----------------------------------------------------------------------------------------------
    # Helper Functions

    # Helper Functions
    # ----------------------------------------------------------------------------------------------

    # ----------------------------------------------------------------------------------------------
    # API (wrapper functions)
    # these are the important functions
    #
    # all functions return dict: { "success": <True/False>, "result": { key: value, ... }}

    def version(self):
        """ get driver version
        - this is used to test if the driver is working
        """
        cmd = [self.STLINK_CLI_PATH, f"sn={self.serial_num}", "--version"]
        msg = " ".join(cmd)
        self.logger.info(msg)

        my_env = os.environ.copy()
        result = run_cmd(cmd, self.VERSION_TIMEOUT_S, env=my_env)
        return result

    def cli_cmd(self, cmd: list, timeout_s=None):
        """ execute cli command built from client
        - cmd should be list of strings

        :param cmd: list of strings
        :param timeout_s: seconds the command may run, default self.timeout_s
        :return: subprocess.CompletedProcess, returncode is not 0 on error or timeout
        """
        _cmd = [self.STLINK_CLI_PATH, f"sn={self.serial_num}"]
        _cmd.extend(cmd)

        msg = " ".join(_cmd)
        self.logger.info(msg)

        my_env = os.environ.copy()
        my_env["LD_LIBRARY_PATH"] = '.'
        result = run_cmd(_cmd, timeout_s or self.timeout_s, env=my_env)
        return result

    #
    # API (wrapper functions)
    # ---------------------------------------------------------------------------------------------
    # ---------------------------------------------------------------------------------------------
    # Prism Player functions
    #

    #
    # Prism Player functions
    # ---------------------------------------------------------------------------------------------
