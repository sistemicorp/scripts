"""Tests for the programmer CLI drivers, public/prism/drivers/nrfprog and stlinkv3mods, and
the run_cmd() timeout each of them has.  Also the aplay timeout of the fake driver.

Run from the scripts repo root: python -m pytest tests
No probe is used, nrfjprog and STM32_Programmer_CLI are replaced with small shell scripts.
"""
import stat
import subprocess
import sys
import time

import pytest

from public.prism.api import ResultAPI
from public.prism.drivers.fake import Fake as fake_module
from public.prism.drivers.nrfprog import NRFProg as nrfprog_module
from public.prism.drivers.nrfprog.NRFProg import NRFProg
from public.prism.drivers.stlinkv3mods import STLINK as stlink_module
from public.prism.drivers.stlinkv3mods.STLINK import STLINKprog

RC_TIMEOUT = 124
assert nrfprog_module.RC_TIMEOUT == stlink_module.RC_TIMEOUT == RC_TIMEOUT

SN = "003600383234511733353533"


def tool(tmp_path, body):
    """ an executable shell script standing in for a CLI tool, :return: its path """
    path = tmp_path / "tool"
    path.write_text("#!/bin/sh\n" + body + "\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return str(path)


# ---- run_cmd, a copy in each driver ----------------------------------------------------------

@pytest.fixture(params=[nrfprog_module, stlink_module], ids=["nrfprog", "stlinkv3mods"])
def run_cmd(request):
    return request.param.run_cmd


def test_run_cmd_returns_the_result(run_cmd):
    result = run_cmd([sys.executable, "-c", "import sys; print('out'); sys.exit(3)"], 10)
    assert result.returncode == 3
    assert result.stdout == "out\n"


def test_run_cmd_timeout_is_a_failed_result(run_cmd):
    """[Unhappy] a hung tool blocked the test item, Prism can not interrupt it"""
    start = time.monotonic()
    result = run_cmd([sys.executable, "-c",
                      "import sys, time; print('partial', flush=True); time.sleep(30)"], 1.0)
    assert time.monotonic() - start < 10
    assert result.returncode == RC_TIMEOUT
    assert result.stdout == "partial\n"
    assert "did not finish within 1.0 seconds" in result.stderr


def test_run_cmd_timeout_stops_children(run_cmd, tmp_path):
    """[Unhappy] a child of the tool kept the output pipe open, so the wait went on after the
    tool was stopped, and the child kept running"""
    pid_file = tmp_path / "child.pid"
    start = time.monotonic()
    result = run_cmd(["sh", "-c", "sleep 30 & echo $! > {}; wait".format(pid_file)], 1.0)
    assert time.monotonic() - start < 10
    assert result.returncode == RC_TIMEOUT
    assert not running(int(pid_file.read_text()))


def test_run_cmd_interrupted_stops_the_tool(run_cmd, tmp_path, monkeypatch):
    """[Unhappy] Ctrl-C while waiting: the tool runs in its own process group, so it does not
    get the SIGINT, and it was left running"""
    pid_file = tmp_path / "tool.pid"
    real_communicate = subprocess.Popen.communicate
    calls = []

    def communicate(self, input=None, timeout=None):
        calls.append(timeout)
        if len(calls) == 1:
            time.sleep(0.5)  # the tool writes its pid
            raise KeyboardInterrupt
        return real_communicate(self, input, timeout)

    monkeypatch.setattr(subprocess.Popen, "communicate", communicate)
    with pytest.raises(KeyboardInterrupt):
        run_cmd(["sh", "-c", "echo $$ > {}; exec sleep 30".format(pid_file)], 10)
    assert not running(int(pid_file.read_text()))


def running(pid, wait_s=2.0):
    """ True if pid is still running after wait_s, a killed process is a zombie until it is
    reaped, which counts as stopped """
    end = time.monotonic() + wait_s
    while True:
        try:
            with open("/proc/{}/stat".format(pid)) as f:
                state = f.read().rsplit(")", 1)[1].split()[0]
        except (FileNotFoundError, ProcessLookupError):
            return False  # gone, also while it was read
        if state == "Z":
            return False
        if time.monotonic() > end:
            return True
        time.sleep(0.05)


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
    (["-c"], ["-c", "sn=" + SN]),
    # already selects a probe
    (["-c", "port=SWD", "sn=123"], ["-c", "port=SWD", "sn=123"]),
    (["-c", "port=SWD SN=123"], ["-c", "port=SWD SN=123"]),
    # no connect option, no probe used
    (["--list"], ["--list"]),
])
def test_stlink_serial_in_connect_option(cmd, expected):
    """[Unhappy] sn= was a bare argument, outside the connect option, STM32_Programmer_CLI
    ignored it and used the first probe"""
    assert STLINKprog(SN)._with_sn(cmd) == expected


@pytest.mark.parametrize("cmd", [["-c port=SWD", "-v"], ["--connect=port=SWD"],
                                 ["-w", "f", "-c port=SWD"]])
def test_stlink_connect_option_one_string_is_refused(tmp_path, monkeypatch, cmd):
    """[Unhappy] review: a connect option as one string got no sn=, the first probe was used"""
    ran = tmp_path / "ran"
    monkeypatch.setattr(STLINKprog, "STLINK_CLI_PATH", tool(tmp_path, "touch {}".format(ran)))
    stlink = STLINKprog(SN)
    assert stlink._with_sn(cmd) is None
    result = stlink.cli_cmd(cmd)
    assert result.returncode != 0
    assert "probe is not selected" in result.stderr
    assert not ran.exists()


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


# ---- fake -------------------------------------------------------------------------------------

def test_fake_sound_timeout_is_shorter_than_the_default_item_timeout(monkeypatch):
    """[Unhappy] prod_v0 plays the sound in its teardown, which has the default item timeout, an
    aplay that hangs made a passing unit TIMEOUT"""
    seen = []
    monkeypatch.setattr(fake_module.subprocess, "run",
                        lambda cmd, timeout, **k: seen.append(timeout) or
                        subprocess.CompletedProcess(cmd, 0, "", ""))
    fake = fake_module.Fake()
    fake._aplay_bin = "aplay"
    fake.play_sound(True)
    fake.play_sound(False)
    assert len(seen) == 2
    assert max(seen) < ResultAPI.TESTITEM_TIMEOUT
