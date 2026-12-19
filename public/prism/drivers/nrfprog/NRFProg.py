#! /usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2022
Martin Guthrie

"""
import os
import re
import logging
import threading
import signal
import subprocess


DRIVER_TYPE = "NRFJPROG"

# nRF Command Line Tools are installed per station, see README.md
NRFJPROG_PATH = './public/tools/nrf-command-line-tools/bin/nrfjprog'


# returncode of a command stopped by its timeout, like the timeout(1) shell command
RC_TIMEOUT = 124


def run_cmd(cmd, timeout, **kwargs):
    """ Run nrfjprog, capturing its text output, stopped after timeout seconds
    - Prism can not interrupt a test item that is blocked in a driver call, a nrfjprog that
      hangs (a probe that stops answering) would hold the channel until it exits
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
    """ check nrfjprog is installed and can load the J-Link library

    :return: <True/False>, <version string or error message>
    """
    try:
        result = subprocess.run([NRFJPROG_PATH, "--version"], capture_output=True,
                                text=True, check=False, timeout=30)
    except FileNotFoundError:
        return False, (f"{NRFJPROG_PATH} not found, install nRF Command Line Tools, "
                       "see drivers/nrfprog/README.md")
    except Exception as e:
        return False, f"{NRFJPROG_PATH} failed: {e}"

    if result.returncode != 0:
        # nrfjprog explains the failure in its first "ERROR:" line
        lines = (result.stdout + result.stderr).splitlines()
        errors = [ln for ln in lines if ln.startswith("ERROR:")] or lines[-1:]
        return False, f"{NRFJPROG_PATH} rc {result.returncode}: {' '.join(errors[:1])}"

    nrfjprog = re.search(r"nrfjprog version: (\S+)", result.stdout)
    jlink = re.search(r"JLinkARM.dll version: (\S+)", result.stdout)
    if not nrfjprog or not jlink:
        return False, f"{NRFJPROG_PATH} version not found in output"

    return True, f"nrfjprog {nrfjprog.group(1)}, JLinkARM {jlink.group(1)}"


class NRFProg:
    """ NRF Prog Tool driver
    - executes the subprocess commands on the correct Segger
    """

    NRF_TARGET = "nrf52"
    # nrfjprog is stopped if it runs longer, see run_cmd()
    TIMEOUT_S = 60.0

    def __init__(self, serial_num, target=NRF_TARGET, timeout_s=TIMEOUT_S):
        """ init

        :param serial_num: JLink serial number
        :param target: nrfjprog family, like nrf52
        :param timeout_s: default seconds nrfjprog may run, keep it shorter than the
                          test item timeout so a hung nrfjprog fails the item
        """
        self.lock = threading.Lock()
        self.logger = logging.getLogger()
        self.serial_num = serial_num
        self.target = target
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

    def set_target(self, target):
        self.logger.info(target)
        self.target = target

    def recover(self, timeout_s=None):
        """ recover target

        :param timeout_s: seconds nrfjprog may run, default self.timeout_s
        :return: subprocess.CompletedProcess, returncode is not 0 on error or timeout
        """
        cmd = [NRFJPROG_PATH]

        cmd.append("--snr")
        cmd.append(self.serial_num)
        cmd.append("-f")
        cmd.append(self.target)
        cmd.append("--recover")

        msg = " ".join(cmd)
        self.logger.info(msg)

        result = run_cmd(cmd, timeout_s or self.timeout_s)
        self.logger.info(result)
        return result

    def program(self, file, sector_erase=True, verify=True, reset=True, timeout_s=None):
        """ program target

        :param file:
        :param sector_erase:
        :param verify:
        :param reset:
        :param timeout_s: seconds nrfjprog may run, default self.timeout_s
        :return: subprocess.CompletedProcess, returncode is not 0 on error or timeout
        """
        cmd = [NRFJPROG_PATH]

        cmd.append("--snr")
        cmd.append(self.serial_num)

        cmd.append("-f")
        cmd.append(self.target)

        # TODO: validate file exists, or maybe the caller has done so

        cmd.append("--program")
        cmd.append(file)

        if sector_erase:
            cmd.append("--sectorerase")

        if verify:
            cmd.append("--verify")

        if reset:
            cmd.append("--reset")

        msg = " ".join(cmd)
        self.logger.info(msg)

        result = run_cmd(cmd, timeout_s or self.timeout_s)
        self.logger.info(result.stdout.replace("\n\n", "\n"))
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
