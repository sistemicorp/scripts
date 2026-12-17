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
import subprocess

from public.prism.drivers.common.subproc import run_cmd

DRIVER_TYPE = "STLINKV3MODS"

# STM32CubeProgrammer is installed per station, see README.md
STLINK_CLI_PATH = './public/tools/STM32CubeProgrammer/bin/STM32_Programmer_CLI'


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

        :param serial_num: STLINK probe serial number, as the probe reports it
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

    def _with_sn(self, cmd: list):
        """ add the probe serial number to the connect option of cmd
        - STM32_Programmer_CLI selects the probe with sn=<serial> inside the connect
          option, -c port=SWD sn=<serial> ..., not as an argument of its own
        - cmd without a connect option (-c, --connect) does not use a probe, it is returned
          as is, and so is cmd that already gives sn=

        :param cmd: list of strings
        :return: list of strings
        """
        _cmd = list(cmd)
        for idx, arg in enumerate(_cmd):
            if arg not in ("-c", "--connect"):
                continue
            # the connect parameters follow, up to the next option
            end = idx + 1
            while end < len(_cmd) and not _cmd[end].startswith("-"):
                end += 1
            params = _cmd[idx + 1:end]
            if not any(p.lower().startswith("sn=") for p in params):
                _cmd.insert(idx + 2 if params else idx + 1, f"sn={self.serial_num}")
            break
        return _cmd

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
        - cmd should be list of strings, for example ["-c", "port=SWD", "-w", <file>, "-v"]
        - the probe serial number is added to the connect option, see _with_sn()

        :param cmd: list of strings
        :param timeout_s: seconds the command may run, default self.timeout_s
        :return: subprocess.CompletedProcess, returncode is not 0 on error or timeout
        """
        _cmd = [self.STLINK_CLI_PATH]
        _cmd.extend(self._with_sn(cmd))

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
