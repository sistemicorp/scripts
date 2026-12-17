"""Tests for the programmer CLI drivers, public/prism/drivers/nrfprog and stlinkv3mods, and
public/prism/drivers/common/subproc.py.

Run from the scripts repo root: python -m pytest tests
No probe is used, nrfjprog and STM32_Programmer_CLI are replaced with small shell scripts.
"""
import stat
import subprocess
import sys
import time

import pytest

from public.prism.drivers.common import subproc
from public.prism.drivers.common.subproc import RC_TIMEOUT, run_cmd
from public.prism.drivers.nrfprog import NRFProg as nrfprog_module
from public.prism.drivers.nrfprog.NRFProg import NRFProg
from public.prism.drivers.stlinkv3mods.STLINK import STLINKprog

SN = "003600383234511733353533"


def tool(tmp_path, body):
    """ an executable shell script standing in for a CLI tool, :return: its path """
    path = tmp_path / "tool"
    path.write_text("#!/bin/sh\n" + body + "\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return str(path)


# ---- run_cmd ----------------------------------------------------------------------------------

def test_run_cmd_returns_the_result():
    result = run_cmd([sys.executable, "-c", "import sys; print('out'); sys.exit(3)"], 10)
    assert result.returncode == 3
    assert result.stdout == "out\n"


def test_run_cmd_timeout_is_a_failed_result():
    """[Unhappy] a hung tool blocked the test item, Prism can not interrupt it"""
    start = time.monotonic()
    result = run_cmd([sys.executable, "-c",
                      "import sys, time; print('partial', flush=True); time.sleep(30)"], 1.0)
    assert time.monotonic() - start < 10
    assert result.returncode == RC_TIMEOUT
    assert isinstance(result.stdout, str) and isinstance(result.stderr, str)
    assert "did not finish within 1.0 seconds" in result.stderr


def test_text_of_timeout_output():
    """[Edge] TimeoutExpired output is bytes even with text=True, or None"""
    assert subproc._text(None) == ""
    assert subproc._text(b"a\xffb") == "a�b"
    assert subproc._text("s") == "s"


# ---- nrfprog ----------------------------------------------------------------------------------

@pytest.fixture
def nrfjprog(tmp_path, monkeypatch):
    def make(body):
        monkeypatch.setattr(nrfprog_module, "NRFJPROG_PATH", tool(tmp_path, body))
    return make


def test_nrfprog_program_ok(nrfjprog):
    nrfjprog('echo "$@"')
    result = NRFProg("683000002").program("fw.hex")
    assert result.returncode == 0
    assert result.stdout.split() == ["--snr", "683000002", "-f", "nrf52", "--program", "fw.hex",
                                     "--sectorerase", "--verify", "--reset"]


@pytest.mark.parametrize("call", [lambda p: p.program("fw.hex", timeout_s=0.5),
                                  lambda p: p.recover(timeout_s=0.5)])
def test_nrfprog_hung_nrfjprog_times_out(nrfjprog, call):
    """[Unhappy] program() and recover() waited forever for a hung nrfjprog"""
    nrfjprog("exec sleep 30")
    start = time.monotonic()
    result = call(NRFProg("683000002"))
    assert time.monotonic() - start < 10
    assert result.returncode == RC_TIMEOUT


def test_nrfprog_default_timeout(monkeypatch):
    seen = []
    monkeypatch.setattr(nrfprog_module, "run_cmd",
                        lambda cmd, timeout, **k: seen.append(timeout) or
                        subprocess.CompletedProcess(cmd, 0, "", ""))
    p = NRFProg("1", timeout_s=7)
    p.program("fw.hex")
    p.recover()
    p.program("fw.hex", timeout_s=3)
    assert seen == [7, 7, 3]
    assert NRFProg("1").timeout_s == NRFProg.TIMEOUT_S


# ---- stlinkv3mods -----------------------------------------------------------------------------

@pytest.mark.parametrize("cmd, expected", [
    # the serial goes in the connect option, after the port
    (["-c", "port=SWD", "-w", "fw.hex"], ["-c", "port=SWD", "sn=" + SN, "-w", "fw.hex"]),
    (["--connect", "port=SWD", "freq=4000", "-e", "all"],
     ["--connect", "port=SWD", "sn=" + SN, "freq=4000", "-e", "all"]),
    # already selects a probe
    (["-c", "port=SWD", "sn=123"], ["-c", "port=SWD", "sn=123"]),
    # no connect option, no probe used
    (["--list"], ["--list"]),
])
def test_stlink_serial_in_connect_option(cmd, expected):
    """[Unhappy] sn= was a bare argument, outside the connect option that selects the probe"""
    assert STLINKprog(SN)._with_sn(cmd) == expected


def test_stlink_cli_cmd(tmp_path, monkeypatch):
    monkeypatch.setattr(STLINKprog, "STLINK_CLI_PATH", tool(tmp_path, 'echo "$@"'))
    result = STLINKprog(SN).cli_cmd(["-c", "port=SWD", "-v"])
    assert result.returncode == 0
    assert result.stdout.split() == ["-c", "port=SWD", "sn=" + SN, "-v"]


def test_stlink_hung_cli_times_out(tmp_path, monkeypatch):
    """[Unhappy] cli_cmd() and version() had no timeout"""
    monkeypatch.setattr(STLINKprog, "STLINK_CLI_PATH", tool(tmp_path, "exec sleep 30"))
    monkeypatch.setattr(STLINKprog, "VERSION_TIMEOUT_S", 0.5)
    stlink = STLINKprog(SN, timeout_s=0.5)
    start = time.monotonic()
    assert stlink.cli_cmd(["-c", "port=SWD"]).returncode == RC_TIMEOUT
    assert stlink.version().returncode == RC_TIMEOUT
    assert time.monotonic() - start < 10
